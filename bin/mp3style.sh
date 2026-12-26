#!/bin/bash
# ---------------------------------------------------------------------------- #
## \file mp3style.sh
## \author Sebastien Beaugrand
## \sa http://beaugrand.chez.com/
## \copyright CeCILL 2.1 Free Software license
# ---------------------------------------------------------------------------- #
# Trouver les répertoires sans liste m3u :
#  find . -type d -exec test ! -f {}/00.m3u \; -print
# ---------------------------------------------------------------------------- #
if [ "$1" = "-i" ]; then
    interactive=1
    shift
else
    interactive=0
fi
if [ "$1" = "m4a" ]; then
    ext="m4a"
    if ! which boxdumper >/dev/null 2>&1; then
        echo "error: boxdumper not found"
        exit 1
    fi
    if ! which ffmpeg >/dev/null 2>&1; then
        echo "error: ffmpeg not found"
        exit 1
    fi
elif [ "$1" = "mp4" ]; then
    ext="mp4"
    if ! which ffprobe >/dev/null 2>&1; then
        echo "error: ffprobe not found"
        exit 1
    fi
else
    ext="mp3"
    if ! which ffmpeg >/dev/null 2>&1; then
        echo "error: ffmpeg not found"
        exit 1
    fi
    if ! which mpg123 >/dev/null 2>&1; then
        echo "error: mpg123 not found"
        exit 1
    fi
fi

if find . -print | grep -P "[^a-zA-Z0-9()',./ [\]_%+-]"; then
    exit 1
fi

dirs=mp3style-dir.tmp
mp3s=mp3style-mp3.tmp
find . -type d -print | LC_ALL=C sort >$dirs
ndir=`cat $dirs | wc -l`
trap "rm $dirs; echo; exit 0" SIGINT

# ---------------------------------------------------------------------------- #
# rdexec
# ---------------------------------------------------------------------------- #
rdexec()
{
    for ((rj = 1; rj <= ndir; ++rj)); do
        rd=`head -n $rj $dirs | tail -n 1`
        eval $1 \""$rd"\" \""$2"\"
    done
}

# ---------------------------------------------------------------------------- #
# rfexec
# ---------------------------------------------------------------------------- #
rfexec()
{
    cd "$1"
    find . -maxdepth 1 -name "*.$ext" -print | LC_ALL=C sort >$mp3s
    nmp3=`cat $mp3s | wc -l`
    for ((ri = 1; ri <= nmp3; ++ri)); do
        rf=`head -n $ri $mp3s | tail -n 1`
        eval $2 \""$rf"\"
    done
    rm $mp3s
    cd - >/dev/null 2>&1
}

# ---------------------------------------------------------------------------- #
# fffb
# ---------------------------------------------------------------------------- #
fffb()
{
    # fffb supprime l'en-tete ID3, donc la pochette
    if ! cover "$1"; then
        echo "error: cover $1"
        return
    fi
    echo -n "$1"
    s=`hexdump -e '/1 "%02X"' -v "$1" | grep -b -o FFFB | \
        head -n 1 | cut -d ':' -f 1`
    if [ -n "$s" ] && ((s > 1)); then
        s=`echo $s | awk '{ print rshift($0, 1) }'`
        echo -n " $s"
        dd status=noxfer if="$1" ibs=$s skip=1 of=mp3.tmp 2>/dev/null
        mv mp3.tmp "$1"
    fi
    echo
}

# ---------------------------------------------------------------------------- #
# ucfirst
# ---------------------------------------------------------------------------- #
ucfirst()
{
    echo "$1"
    echo "$1" | cut -c3- |\
    awk 'BEGIN { FS = " *|_" }
    {
        printf "mv \"%s\" \"", $0;
        for(j = 1; j <= NF; j++) {
            if (j == 2 && $j != "-") {
                printf "- ";
            }
            size = length($j);
            printf "%c",toupper(substr($j, 1, 1));
            for(i = 2; i <= size; i++) {
                if (substr($j, i - 1, 1) == "(") {
                    printf "%s",toupper(substr($j, i, 1));
                } else {
                    printf "%c",tolower(substr($j, i, 1));
                }
            }
            if (j < NF) {
                printf " ";
            }
        }
        printf "\"\n";
    }
    ' | awk '{ system($0) }' 2>/dev/null
}

# ---------------------------------------------------------------------------- #
# cover
# Extrait la pochette du morceau dans cover.jpg ou cover.png, si absente
# ---------------------------------------------------------------------------- #
cover()
{
    if [ -f cover.jpg ] || [ -f cover.png ]; then
        return 0
    fi
    codec=`ffprobe -v error -select_streams v:0 \
        -show_entries stream=codec_name -of csv=p=0 "$1" | head -n 1`
    case "$codec" in
        "") return 0;;
        mjpeg) img=cover.jpg;;
        png) img=cover.png;;
        *) echo "error: cover codec $codec"; return 1;;
    esac
    if ! ffmpeg -nostdin -v error -y -i "$1" -map 0:v:0 -c copy \
        -frames:v 1 -update 1 -f image2 $img; then
        rm -f $img
        return 1
    fi
    echo "$img"
}

# ---------------------------------------------------------------------------- #
# tag
# ---------------------------------------------------------------------------- #
tag()
{
    echo "$1"
    size=`stat -c "%s" "$1"`
    if ((size == 0)); then
        return
    fi
    if ! cover "$1"; then
        echo "error: cover $1"
        return
    fi
    f=`basename "$1"`
    i=`echo ${f:0:2} | awk '{ print $0 + 0 }'`
    title=`echo "${f%.$ext}" | cut -c6-`
    if [ $ext = "m4a" ]; then
        opts="-f ipod"
    else
        opts="-id3v2_version 3 -write_id3v1 1 -f mp3"
    fi
    if ffmpeg -nostdin -v error -y -i "$1" -map 0:a -c copy \
        -map_metadata -1 -map_chapters -1 \
        -metadata artist="$artist" -metadata album="$album" \
        -metadata date="$year" -metadata track=$i -metadata title="$title" \
        $opts mp3.tmp; then
        mv mp3.tmp "$1"
    else
        echo "error: ffmpeg $1"
        rm -f mp3.tmp
    fi
}

# ---------------------------------------------------------------------------- #
# rtag
# ---------------------------------------------------------------------------- #
rtag()
{
    dir="$1"
    if [ "$dir" = "." ]; then
        dir=`pwd`
    fi
    dir=${dir##*/}
    artist=`echo "$dir" | awk -F ' - ' '{ print $1 }'`
      year=`echo "$dir" | awk -F ' - ' '{ print $2 }'`
     album=`echo "$dir" | awk -F ' - ' '{ print $3 }'`
    echo "artist=$artist year=$year album=$album"
    if [ -z "$album" ]; then
        return
    fi
    rfexec "$1" tag
}

# ---------------------------------------------------------------------------- #
# list
# ---------------------------------------------------------------------------- #
list()
{
    echo "$1"
    size=`stat -c "%s" "$1"`
    if ((size == 0)); then
        echo "warn: size = 0"
        return
    fi
    f=`basename "$1"`
    i=`echo ${f:0:2} | awk '{ print $0 + 0 }'`
    title=`echo "${f%.$ext}" | cut -c6-`
    mp3=`printf %02d $i`" - $title.$ext"
    if [ $ext = "mp3" ]; then
        time=`mpg123 -t "$mp3" 2>&1 | tail -n 1`
        time=`echo $time | cut -d ']' -f 1 | cut -d '[' -f 2 |\
            awk -F ':' '{ print $1 * 60 + $2 }'`
    elif [ $ext = "m4a" ]; then
        time=`boxdumper "$mp3" | grep -m 1 duration`
        time=`echo $time | cut -d '.' -f 1 | cut -d '(' -f 2 |\
            awk -F ':' '{ print $1 * 3600 + $2 * 60 + $3 }'`
    else
        time=`ffprobe "$mp3" 2>&1 | grep Duration |\
            awk -F: '{ print $2 * 3600 + $3 * 60 + int($4) }'`
    fi
    if ((time == 0)); then
        echo "warn: time = 0"
        return
    fi
    echo "#EXTINF:$time,$artist - $title" >>00.m3u
    echo "$mp3" >>00.m3u
}

# ---------------------------------------------------------------------------- #
# rlist
# ---------------------------------------------------------------------------- #
rlist()
{
    dir="$1"
    if [ "$dir" = "." ]; then
        dir=`pwd`
    fi
    dir=${dir##*/}
    artist=`echo "$dir" | awk -F ' - ' '{ print $1 }'`
      year=`echo "$dir" | awk -F ' - ' '{ print $2 }'`
     album=`echo "$dir" | awk -F ' - ' '{ print $3 }'`
    echo "artist=$artist year=$year album=$album"
    if [ -z "$album" ]; then
        return
    fi
    echo "#EXTM3U" >"$1/00.m3u"
    rfexec "$1" list
}

# ---------------------------------------------------------------------------- #
# myRead
# ---------------------------------------------------------------------------- #
myRead()
{
    if [ $interactive = 0 ]; then
        return 0
    fi

    echo -n "$1 ? (o/N) "
    read ret
    if [ "$ret" != o ]; then
        return 1
    else
        return 0
    fi
}

# ---------------------------------------------------------------------------- #
# main
# ---------------------------------------------------------------------------- #
myRead "rchmod644" && find . -type f -exec chmod 644 {} \;
if [ $ext = "mp3" ]; then
    myRead "fffb" && rdexec rfexec fffb
fi
myRead "dirnames"  && rdexec ucfirst
find . -type d -print | LC_ALL=C sort >$dirs
myRead "filenames" && rdexec rfexec ucfirst
if [ $ext = "mp3" ] || [ $ext = "m4a" ]; then
    myRead "tags" && rdexec rtag
fi
myRead "lists" && rdexec rlist

rm $dirs

exit 0
