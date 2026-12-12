#!/usr/bin/env python3
# ---------------------------------------------------------------------------- #
## \file ntpd-test.py
## \author Sebastien Beaugrand
## \sa http://beaugrand.chez.com/
## \copyright CeCILL 2.1 Free Software license
## \note Mini serveur NTP de test : affiche chaque requête reçue et répond.
##       Usage : sudo python3 -I ntpd-test.py
##       avec un firmware compilé avec -DNTP_SERVER=<ip du PC>
# ---------------------------------------------------------------------------- #
import socket, struct, time
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind(('0.0.0.0', 123))
print('en écoute sur udp/123')
while True:
    d, a = s.recvfrom(1024)
    print(time.strftime('%T'), 'requête de', a, len(d), 'octets', d[:4].hex())
    t = time.time() + 2208988800
    ts = struct.pack('!II', int(t), int((t % 1) * 2**32))
    s.sendto(bytes([0x1c, 2, 6, 0xec]) + 8 * b'\0' + b'LOCL' + ts * 4, a)
