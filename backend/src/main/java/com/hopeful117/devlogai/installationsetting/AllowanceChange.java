package com.hopeful117.devlogai.installationsetting;

import java.time.OffsetDateTime;

public record AllowanceChange(Integer oldValue, int newValue, String actorPrincipalId,
                              String actorClientId, String actorKind,
                              OffsetDateTime changedAt) { }
