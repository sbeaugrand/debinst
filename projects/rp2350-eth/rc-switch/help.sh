if [ -f `basename $0` ]; then
    dir=.
else
    dir=..
    cd ..
fi
make help

echo "# AES key (before cmake)" | grep --color ".*"
echo "python3 -c 'import secrets; print(secrets.token_hex(16))' > aes.key"
echo
echo "# Send a code" | grep --color ".*"
echo "./client.py <code>  # with local IP 192.168.1.10"
echo
echo "# NTP clock" | grep --color ".*"
echo "cmake .. -DPICO_SDK_PATH=~/data/tmp/install-build/pico-sdk -DPICO_BOARD=waveshare_rp2350_eth -DNTP_CLOCK=ON"
echo
