/^Relocation information/ { sec = $0; sections++; next }
sec == "" || sec ~ /__TEXT,__text/ { next }
$1 ~ /^[0-9a-fA-F]+$/ && NF >= 5 {
    if ($4 == "n/a" || $5 != "VANILLA" || $3 != "long") { print sec ": " $0; bad++ }
}
END {
    if (!sections || bad) { print "Relocation check failed or unrecognized otool output"; exit 1 }
    print "Relocation check passed (upstream Leopard rule)."
}
