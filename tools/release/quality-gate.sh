#!/usr/bin/env bash
# Aggregate gate for the required pull-request and release checks (ADR-090 D15).
#
# A job whose component is required must have succeeded. A job whose component the impact
# classification marked as not required may be skipped. Any failed, cancelled or missing
# classification, or any unknown requirement value, fails closed.
set -euo pipefail

fail() {
    echo "❌ $1" >&2
    exit 1
}

# Impact classification must have succeeded. Missing or unknown values never pass.
[[ "${IMPACT_STATUS:-}" == success ]] || fail "Change impact classification did not succeed (status: ${IMPACT_STATUS:-missing})."

# Requirement flags: anything other than the literal "false" means required.
application_required=true
operations_required=true
[[ "${APPLICATION_REQUIRED:-true}" == false ]] && application_required=false
[[ "${OPERATIONS_REQUIRED:-true}" == false ]] && operations_required=false

echo "Fast Validation Gate: ${FAST_VALIDATION_STATUS:-missing} (run here: ${RUN_FAST_VALIDATION:-missing})"
echo "Impact: application_required=$application_required operations_required=$operations_required"
echo "Maven=${MAVEN_STATUS:-missing} Frontend=${FRONTEND_STATUS:-missing} E2E=${FRONTEND_E2E_STATUS:-missing}"
echo "AI runtime=${AI_ENGINE_RUNTIME_STATUS:-missing} AI tests=${AI_ENGINE_TESTS_STATUS:-missing} Operations=${OPERATIONS_STATUS:-missing}"

if [[ "${RUN_FAST_VALIDATION:-}" == true ]]; then
    [[ "${FAST_VALIDATION_STATUS:-}" == success ]] || {
        echo "❌ Required Fast Validation Gate did not succeed."
        exit 1
    }
else
    [[ "${FAST_VALIDATION_STATUS:-}" == skipped ]] || {
        echo "❌ External-gate mode requires the local Fast Validation Gate to be skipped."
        exit 1
    }
fi

# check_component <label> <required> <status>
check_component() {
    local label=$1 required=$2 status=$3
    if [[ "$required" == true ]]; then
        [[ "$status" == success ]] || fail "Required $label did not succeed (status: ${status:-missing})."
    else
        case "$status" in
            success|skipped) ;;
            *) fail "Not-required $label ended in an unexpected state (status: ${status:-missing})." ;;
        esac
    fi
}

for pair in \
    "Maven Tests and JaCoCo|${MAVEN_STATUS:-}" \
    "Frontend Unit Tests and Build|${FRONTEND_STATUS:-}" \
    "Frontend E2E (SPA smoke)|${FRONTEND_E2E_STATUS:-}" \
    "AI Engine Locked Image Runtime Smoke|${AI_ENGINE_RUNTIME_STATUS:-}" \
    "AI Engine Provider-Free Tests|${AI_ENGINE_TESTS_STATUS:-}"; do
    check_component "${pair%%|*}" "$application_required" "${pair#*|}"
done
check_component "Operations validation" "$operations_required" "${OPERATIONS_STATUS:-}"

echo "✅ Fast Validation Gate and all required quality checks passed."
