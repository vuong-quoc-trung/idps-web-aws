"""Phase 1 database, API, correlation and detection fixtures, local PostgreSQL only."""
from test_p02 import main

if __name__=="__main__":
    main(("p03_", "suricata_origin::tests::","events::tests::","security_detection::tests::",
          "nginx_detection::tests::","foundation_tests::app_auth_threshold","foundation_tests::app_burst",
          "foundation_tests::app_authorization","foundation_tests::app_windows",
          "foundation_tests::app_new_behavior","foundation_tests::post_proxy_origin",
          "https_research::tests::","application_audit_display_redaction_and_strict_contract",
          "triage_permissions_conflicts_history_and_rule_evidence","extended_sensor_rules_never_queue"))
