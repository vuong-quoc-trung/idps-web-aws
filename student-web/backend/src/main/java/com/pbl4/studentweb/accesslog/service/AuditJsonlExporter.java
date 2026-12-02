package com.pbl4.studentweb.accesslog.service;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.nio.file.attribute.*;
import java.util.*;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import tools.jackson.databind.json.JsonMapper;

/** Bounded synchronous JSONL writer. Reopening each append follows rename/create rotation. */
@Component
public class AuditJsonlExporter {
    public static final int MAX_LINE_BYTES = 16 * 1024;
    private static final Set<PosixFilePermission> DIR_MODE = PosixFilePermissions.fromString("rwx------");
    private final boolean enabled;
    private final Path path;
    private final String sourceInstance;
    private final byte[] key;
    private byte[] sessionKey;
    @Value("${app.native.session-key:}")
    void configureSessionKey(String secret) {
        if (secret.isEmpty()) return;
        if (!secret.matches("[0-9a-f]{64}")) throw new IllegalArgumentException("Invalid native session key");
        this.sessionKey = secret.getBytes(StandardCharsets.US_ASCII);
    }
    private final long maxFileBytes;
    private final JsonMapper mapper;
    private final boolean groupReadable;
    private final Set<PosixFilePermission> fileMode;

    public AuditJsonlExporter(JsonMapper mapper, @Value("${app.audit.file.enabled:false}") boolean enabled,
            @Value("${app.audit.file.path:./logs/audit.log}") String path,
            @Value("${app.audit.source-instance:student-web}") String sourceInstance,
            @Value("${app.audit.file.hmac-key:}") String hmacKey,
            @Value("${app.audit.file.max-bytes:67108864}") long maxFileBytes,
            @Value("${app.audit.file.group-readable:false}") boolean groupReadable) {
        this.mapper = mapper;
        this.enabled = enabled;
        this.path = Path.of(path).toAbsolutePath().normalize();
        this.sourceInstance = sourceInstance;
        this.key = hmacKey.getBytes(StandardCharsets.UTF_8);
        this.maxFileBytes = maxFileBytes;
        this.groupReadable = groupReadable;
        this.fileMode = PosixFilePermissions.fromString(groupReadable ? "rw-r-----" : "rw-------");
        if (enabled && (key.length < 32 || maxFileBytes < MAX_LINE_BYTES
                || !sourceInstance.matches("[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")))
            throw new IllegalArgumentException("Audit JSONL requires a >=32-byte HMAC key, valid source instance and file limit >=16384");
    }

    public void append(AuditEvent event) throws IOException { append(event, null); }

    public synchronized void append(AuditEvent event, SecuritySignals signals) throws IOException {
        if (!enabled) return;
        byte[] json = mapper.writeValueAsBytes(envelope(event, signals));
        if (json.length + 1 > MAX_LINE_BYTES) throw new IOException("Audit JSONL line exceeds configured safety limit");
        Path parent = path.getParent();
        Files.createDirectories(parent, PosixFilePermissions.asFileAttribute(DIR_MODE));
        // Only the application may replace files while this writer validates them.
        var directory = Files.readAttributes(parent, PosixFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
        var owner = parent.getFileSystem().getUserPrincipalLookupService()
                .lookupPrincipalByName(System.getProperty("user.name"));
        if (!directory.isDirectory() || !directory.owner().equals(owner)
                || directory.permissions().contains(PosixFilePermission.GROUP_WRITE)
                || directory.permissions().contains(PosixFilePermission.OTHERS_WRITE))
            throw new IOException("Audit JSONL parent directory must be owned by the application and not shared-writable");
        if (groupReadable && (!directory.permissions().contains(PosixFilePermission.GROUP_READ)
                || !directory.permissions().contains(PosixFilePermission.GROUP_EXECUTE)
                || directory.permissions().contains(PosixFilePermission.OTHERS_READ)
                || directory.permissions().contains(PosixFilePermission.OTHERS_EXECUTE)
                || ((Integer) Files.getAttribute(parent, "unix:mode", LinkOption.NOFOLLOW_LINKS) & 02000) == 0))
            throw new IOException("Shared audit JSONL requires a setgid directory with group-only read access");
        boolean existed = Files.exists(path, LinkOption.NOFOLLOW_LINKS);
        if (existed) {
            var attributes = Files.readAttributes(path, PosixFileAttributes.class, LinkOption.NOFOLLOW_LINKS);
            if (!attributes.isRegularFile() || !attributes.owner().equals(owner)
                    || (groupReadable && !attributes.group().equals(directory.group())))
                throw new IOException("Audit JSONL target must be an application-owned regular file");
            Files.setPosixFilePermissions(path, fileMode);
        }
        try (var channel = FileChannel.open(path,
                Set.of(StandardOpenOption.CREATE, StandardOpenOption.WRITE, StandardOpenOption.APPEND, LinkOption.NOFOLLOW_LINKS),
                PosixFilePermissions.asFileAttribute(fileMode)); var lock = channel.lock()) {
            long originalSize = channel.size();
            if (originalSize + json.length + 1 > maxFileBytes)
                throw new IOException("Audit JSONL file limit reached; rotation is required");
            byte[] line = Arrays.copyOf(json, json.length + 1);
            line[line.length - 1] = '\n';
            try {
                var bytes = ByteBuffer.wrap(line);
                while (bytes.hasRemaining()) channel.write(bytes);
                channel.force(true);
            } catch (IOException failure) {
                try { channel.truncate(originalSize); channel.force(true); }
                catch (IOException rollbackFailure) { failure.addSuppressed(rollbackFailure); }
                throw failure;
            }
        }
        if (!existed) {
            try (var directoryChannel = FileChannel.open(parent, StandardOpenOption.READ)) { directoryChannel.force(true); }
        }
    }

    private Map<String, Object> envelope(AuditEvent event, SecuritySignals signals) {
        var result = new LinkedHashMap<String, Object>();
        result.put("schema_version", "1.0");
        result.put("event_id", event.eventId());
        result.put("source", "STUDENT_AUDIT");
        result.put("source_instance", sourceInstance);
        result.put("timestamp", event.timestamp().toString());
        result.put("request_id", event.requestId());
        result.put("client_ip", event.clientIp());
        result.put("peer_ip", event.peerIp());
        result.put("user_id", pseudonym("user_id", event.userId() == null ? null : event.userId().toString()));
        result.put("username", pseudonym("username", event.username()));
        result.put("role", event.role());
        result.put("session_hmac", pseudonym("session", event.sessionId()));
        result.put("http_method", event.httpMethod());
        result.put("uri_path", event.uriPath());
        result.put("query_string", event.queryString());
        result.put("status_code", event.statusCode());
        result.put("latency_ms", event.latencyMs());
        result.put("user_agent", event.userAgent());
        result.put("event_type", "http_request");
        result.put("outcome", event.statusCode() >= 400 ? "failure" : "success");
        result.put("dest_ip", event.localIp());
        result.put("src_port", event.peerPort());
        result.put("dest_port", event.localPort());
        result.put("transport", "HTTP");
        result.put("flow_id", null);
        result.put("request_bytes", null);
        result.put("response_bytes", null);
        result.put("flow", null);
        result.put("redacted", true);
        result.put("truncated", event.truncated());
        if (signals != null && !signals.reasons().isEmpty()) {
            var security = new LinkedHashMap<String, Object>();
            security.put("reasons", signals.reasons().stream().map(Enum::name).sorted().toList());
            security.put("account_hmac", pseudonym("attempted_account", signals.account()));
            security.put("object_hmac", pseudonym("object", signals.object()));
            security.put("forbidden_fields", signals.fields().stream().sorted().toList());
            result.put("security", security);
        }
        return result;
    }

    public String accountLeaseSelector(long userId) {
        if (!enabled || key.length < 32) throw new IllegalStateException("Authenticated audit pseudonyms required");
        return "account-" + pseudonym("user_id", Long.toString(userId)).substring("hmac-sha256:".length());
    }

    public String sessionLeaseSelector(long userId, String sessionId) {
        if (!enabled || key.length < 32) throw new IllegalStateException("Authenticated audit pseudonyms required");
        return pseudonym("user_id", Long.toString(userId)).substring("hmac-sha256:".length())
            + "." + pseudonym("session", sessionId).substring("hmac-sha256:".length());
    }

    private String pseudonym(String purpose, String value) {
        if (value == null) return null;
        try {
            var mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec("session".equals(purpose) && sessionKey != null ? sessionKey : key, "HmacSHA256"));
            return "hmac-sha256:" + HexFormat.of().formatHex(mac.doFinal((purpose + ":" + value).getBytes(StandardCharsets.UTF_8)));
        } catch (java.security.GeneralSecurityException e) {
            throw new IllegalStateException("Audit pseudonymization is unavailable");
        }
    }
}
