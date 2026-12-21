#!/usr/bin/env python3
# ---------------------------------------------------------------------------- #
## \file client.py
## \author Sebastien Beaugrand
## \sa http://beaugrand.chez.com/
## \copyright CeCILL 2.1 Free Software license
## \note Envoi d'un code à l'émetteur rc-switch par défi/réponse AES-128 :
##       "?"            -> nonce de 128 bits en hexadécimal
##       "<enc> <mac>"  -> "ok" ou "ko", en hexadécimal
##       code sur 32 bits big endian, jamais envoyé en clair :
##       enc = code ^ AES-128(clé, nonce ^ (1 || 0^120)) (4 premiers octets)
##       mac = AES-128(clé, nonce ^ (0^96 || code))
##       Usage : python3 -I client.py <code> [--host 192.168.1.200]
##       Dépendance : python3-cryptography
# ---------------------------------------------------------------------------- #
import argparse, os, socket, sys
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

DIR = os.path.dirname(os.path.abspath(__file__))

p = argparse.ArgumentParser(description="Envoi d'un code à rc-switch")
p.add_argument('code', type=int, help='code décimal sur 25 bits au plus')
p.add_argument('--host', default='192.168.1.200')
p.add_argument('--port', type=int, default=1000)
p.add_argument('--key', default=os.path.join(DIR, 'aes.key'),
               help='fichier de la clé (32 chiffres hexadécimaux)')
p.add_argument('--timeout', type=float, default=3)
a = p.parse_args()
if not 0 <= a.code < 1 << 25:
    sys.exit('code hors limites')
with open(a.key) as f:
    key = bytes.fromhex(f.read().strip())
if len(key) != 16:
    sys.exit(a.key + ' : 32 chiffres hexadécimaux attendus')

with socket.create_connection((a.host, a.port), a.timeout) as s:
    f = s.makefile('rw', newline='\n')
    f.write('?\n')
    f.flush()
    nonce = bytes.fromhex(f.readline().strip())
    if len(nonce) != 16:
        sys.exit('nonce invalide')
    code = a.code.to_bytes(4, 'big')
    e = Cipher(algorithms.AES(key), modes.ECB()).encryptor()
    ks = e.update(bytes([nonce[0] ^ 1]) + nonce[1:])
    mac = e.update(bytes(x ^ y for x, y in zip(nonce, bytes(12) + code)))
    enc = bytes(x ^ y for x, y in zip(code, ks))
    f.write(f'{enc.hex()} {mac.hex()}\n')
    f.flush()
    r = f.readline().strip()
print(f'0x{a.code:08x} {r}')
sys.exit(0 if r == 'ok' else 1)
