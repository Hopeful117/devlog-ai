import { canonicalAddress } from './canonical-address';

describe('canonicalAddress', () => {
  it.each(['localhost', '127.0.0.1'])('replaces %s and keeps the rest of the address', (host) => {
    expect(canonicalAddress(`http://${host}:18092/projects?a=1#x`, 'devlog.localhost')).toBe(
      'http://devlog.localhost:18092/projects?a=1#x',
    );
  });

  it.each(['http://devlog.localhost:18092/projects', 'http://192.168.1.20:18092/'])(
    'leaves %s unchanged',
    (address) => {
      expect(canonicalAddress(address, 'devlog.localhost')).toBeNull();
    },
  );

  it('does nothing without a canonical host name, as with the development server', () => {
    expect(canonicalAddress('http://localhost:4200/', null)).toBeNull();
  });
});
