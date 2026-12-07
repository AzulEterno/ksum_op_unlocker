#!/system/bin/sh
exec sh "${0%/*}/partition-flash.sh" abl "$@"
