/**
 * Core and Keycloak only accept the browser from one host name. Opened through another name of this
 * computer, sign-in succeeds but its token cannot be read, and every request goes to Core without one.
 *
 * Returns the same address on the accepted host name, or null when there is nothing to change.
 */
export function canonicalAddress(current: string, canonicalHostname: string | null): string | null {
  const url = new URL(current);
  if (!canonicalHostname || !['localhost', '127.0.0.1'].includes(url.hostname)) return null;
  if (url.hostname === canonicalHostname) return null;
  url.hostname = canonicalHostname;
  return url.href;
}
