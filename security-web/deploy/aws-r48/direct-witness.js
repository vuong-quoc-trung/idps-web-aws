// One opaque witness per edge request. Only its digest enters the observation logs.
import nodecrypto from "crypto";

function marker(r) {
    if (!r.variables.ws_direct_witness) {
        r.variables.ws_direct_witness =
            Buffer.from(crypto.getRandomValues(new Uint8Array(32))).toString("hex");
    }
    return r.variables.ws_direct_witness;
}

function digest(r) {
    const witness = r.variables.ws_direct_witness;
    if (!witness) return "";
    const id = r.variables.request_id;
    return nodecrypto.createHash("sha256").update(id + ":" + witness).digest("hex");
}

export default { marker, digest };
