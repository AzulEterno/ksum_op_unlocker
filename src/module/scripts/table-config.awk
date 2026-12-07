# Preserve supported DTBO v0 header/entry metadata when rebuilding.
function reject() { bad=1; exit 1 }
/^dt_table_header:/ { header=1; next }
/^dt_table_entry\[/ {
  if (entries && fields != 6) reject()
  if (!header || magic!="d7b7ab1e" || hs!=32 || es!=32 || eo!=32 || version!=0 || count<1) reject()
  if (page!=2048 && page!=4096 && page!=8192 && page!=16384 && page!=65536) reject()
  index_text=$1; sub(/^dt_table_entry\[/,"",index_text); sub(/\]:$/,"",index_text)
  if (index_text !~ /^[0-9]+$/ || index_text+0 != entries) reject()
  if (!entries) printf "  page_size=%s\n  version=0\n",page
  printf "dtb.%d\n",entries++
  fields=0; delete seen; next
}
$2=="=" && !entries {
  if ($1=="magic") magic=$3
  if ($1=="header_size") hs=$3
  if ($1=="dt_entry_size") es=$3
  if ($1=="dt_entries_offset") eo=$3
  if ($1=="dt_entry_count") count=$3
  if ($1=="page_size") page=$3
  if ($1=="version") version=$3
}
$2=="=" && entries && ($1=="id" || $1=="rev" || $1 ~ /^custom\[[0-3]\]$/) {
  if (seen[$1]++ || length($3)!=8 || $3 ~ /[^0-9a-fA-F]/) reject()
  name=$1; gsub(/[\[\]]/,"",name)
  printf "  %s=0x%s\n",name,$3
  fields++
}
END { if (bad || !entries || entries!=count || fields!=6) exit 1 }
