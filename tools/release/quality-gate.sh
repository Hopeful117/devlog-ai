#!/usr/bin/env bash
set -euo pipefail

required=(
    "$MAVEN_STATUS"
    "$FRONTEND_STATUS"
    "$FRONTEND_E2E_STATUS"
    "$AI_ENGINE_RUNTIME_STATUS"
    "$AI_ENGINE_TESTS_STATUS"
)

echo "Fast Validation Gate: $FAST_VALIDATION_STATUS (run here: $RUN_FAST_VALIDATION)"
echo "Maven=$MAVEN_STATUS Frontend=$FRONTEND_STATUS E2E=$FRONTEND_E2E_STATUS"
echo "AI runtime=$AI_ENGINE_RUNTIME_STATUS AI tests=$AI_ENGINE_TESTS_STATUS"

if [[ "$RUN_FAST_VALIDATION" == true ]]; then
    [[ "$FAST_VALIDATION_STATUS" == success ]] || {
        echo "❌ Required Fast Validation Gate did not succeed."
        exit 1
    }
else
    [[ "$FAST_VALIDATION_STATUS" == skipped ]] || {
        echo "❌ External-gate mode requires the local Fast Validation Gate to be skipped."
        exit 1
    }
fi

for status in "${required[@]}"; do
    [[ "$status" == success ]] || {
        echo "❌ At least one required application quality job did not succeed."
        exit 1
    }
done

echo "✅ Fast Validation Gate and all required quality checks passed."
