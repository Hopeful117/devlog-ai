package com.hopeful117.devlogai.provisioning;

/**
 * Capability for the isolated provisioning package to create an ownerless project
 * before the first-human owner grant is committed in the same outer transaction.
 *
 * <p>The constructor is package-private: ordinary API callers cannot manufacture
 * this capability or select the ownerless creation path.</p>
 */
public final class OwnerlessProjectProvisioningPermit {
    OwnerlessProjectProvisioningPermit() {
    }
}
