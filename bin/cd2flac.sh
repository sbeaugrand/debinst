#!/bin/bash
# ---------------------------------------------------------------------------- #
## \file cd2flac.sh
## \author Sebastien Beaugrand
## \sa http://beaugrand.chez.com/
## \copyright CeCILL 2.1 Free Software license
## \brief Encode en flac un album extrait par icedax (cf. cd2mp3.sh)
## \note Usage: cd2flac.sh [repertoire] [annee]
##       L'album est genere dans le repertoire courant.
# ---------------------------------------------------------------------------- #
dir="${1:-album}"
year="$2"
m3u="00.m3u"
cddb="$dir/audio.cddb"

for cmd in flac metaflac; do
    if ! command -v $cmd > /dev/null; then
        echo "$cmd introuvable : sudo apt install flac" >&2
        exit 1
    fi
done
if [ ! -f "$cddb" ]; then
    echo "$cddb introuvable" >&2
    exit 1
fi

# ---------------------------------------------------------------------------- #
# fonctions
# ---------------------------------------------------------------------------- #
# valeur d'un champ cddb (un champ long peut etre sur plusieurs lignes)
field()
{
    grep "^$1=" "$cddb" | cut -d '=' -f 2- | tr -d '\r\n'
}

# espaces multiples et espaces de debut et de fin
trim()
{
    sed -E 's/[[:space:]]+/ /g; s/^ //; s/ $//'
}

# majuscule a chaque mot, le reste est inchange (AC/DC, U2...)
camel()
{
    sed -E 's/(^|[ (/-])([[:lower:]])/\1\U\2/g'
}

# un nom de fichier ne peut pas contenir de /
filename()
{
    tr '/' '-'
}

# ---------------------------------------------------------------------------- #
# cddb
# ---------------------------------------------------------------------------- #
title=`field DTITLE`
artist=`echo "${title%% / *}" | trim`
album=`echo "${title#* / }" | trim`
# "Artist / Artist   Album" -> "Album"
if [ "$album" != "$artist" ]; then
    album="${album#"$artist "}"
    album="${album#- }"
fi
if [ -z "$year" ]; then
    year=`field DYEAR`
fi
comment=`field DISCID`
if [ -z "$artist" ] || [ -z "$album" ]; then
    echo "DTITLE absent de $cddb" >&2
    exit 1
fi
while [[ ! "$year" =~ ^[0-9]{4}$ ]]; do
    echo -n "year ? "
    read year || exit 1
done
out=`echo "$artist" | camel | filename`
out="$out - $year - "`echo "$album" | camel | filename`

echo "artist=$artist"
echo "album=$album"
echo "year=$year"
echo "comment=$comment"
echo "dir=$out"
echo -n "continue ? (O/n) "
read ret
if [ "$ret" = n ]; then
    exit 0
fi
mkdir -p "$out" || exit 1

# ---------------------------------------------------------------------------- #
# encode
# ---------------------------------------------------------------------------- #
titles=()
files=()
for wav in "$dir"/audio_[0-9][0-9].wav; do
    if [ ! -f "$wav" ]; then
        echo "pas de wav dans $dir" >&2
        exit 1
    fi
    num=${wav##*_}
    num=${num%.wav}
    ((track = 10#$num))
    title=`field TTITLE$((track - 1)) | trim`
    file="$num - "`echo "$title" | filename`".flac"
    titles+=("$title")
    files+=("$file")
    if [ -f "$out/$file" ]; then
        echo -n "$file existe, ecraser ? (o/N) "
        read ret
        if [ "$ret" != o ]; then
            continue
        fi
    fi
    flac --best --verify --silent --force\
      -T "TITLE=$title"\
      -T "ARTIST=$artist"\
      -T "ALBUM=$album"\
      -T "COMMENT=$comment"\
      -T "DATE=$year"\
      -T "TRACKNUMBER=$track"\
      -o "$out/$file" "$wav" || exit 1
    chmod 644 "$out/$file"
    echo "$file"
done

# ---------------------------------------------------------------------------- #
# playlist
# ---------------------------------------------------------------------------- #
cd "$out" || exit 1
if [ -f $m3u ]; then
    echo -n "$m3u existe, ecraser ? (o/N) "
    read ret
    if [ "$ret" != o ]; then
        exit 0
    fi
fi
echo "#EXTM3U" > $m3u
for i in "${!files[@]}"; do
    samples=`metaflac --show-total-samples "${files[$i]}"`
    rate=`metaflac --show-sample-rate "${files[$i]}"`
    echo "#EXTINF:$((samples / rate)),$artist - ${titles[$i]}" >> $m3u
    echo "${files[$i]}" >> $m3u
done
chmod 644 $m3u
