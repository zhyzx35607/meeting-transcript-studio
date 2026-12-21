set -euo pipefail
command -v ffmpeg
command -v ffprobe
test -x "$(command -v ffmpeg)"
test -x "$(command -v ffprobe)"
ffmpeg -version && ffprobe -version
ffmpeg -version | grep -Eq '^ffmpeg version [0-9]+(\.[0-9]+)*([-.][^ ]+)? '
ffprobe -version | grep -Eq '^ffprobe version [0-9]+(\.[0-9]+)*([-.][^ ]+)? '
