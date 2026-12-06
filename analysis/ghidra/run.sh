#!/bin/bash
# usage: tools/ghidra_work/run.sh label            (once; labels + creates functions, saved in project)
#        tools/ghidra_work/run.sh decomp Class1,Class2 [hexRVA,hexRVA]  (class-name prefixes; optional: only those functions, written to <class>.part.c)
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
export JAVA_HOME="${JAVA_HOME:?Set JAVA_HOME to a JDK 21 installation}"
G="$ROOT/tools/ghidra/ghidra_11.4.3_PUBLIC/support/analyzeHeadless"
P="$(cygpath -w "$HERE/${PROJ:-proj}")"
S="$(cygpath -w "$ROOT/analysis/script.json")"
case "$1" in
label) "$G" "$P" rz -process libil2cpp.so -noanalysis -scriptPath "$(cygpath -w "$HERE/scripts")" -postScript label.py "$S" ;;
decomp) "$G" "$P" rz -process libil2cpp.so -noanalysis -readOnly -scriptPath "$(cygpath -w "$HERE/scripts")" -postScript decomp.py "$S" "$(cygpath -w "$ROOT/analysis/decomp")" "$2" "$3" "$4" ;;
xref) "$G" "$P" rz -process libil2cpp.so -noanalysis -readOnly -scriptPath "$(cygpath -w "$HERE/scripts")" -postScript xref.py "$(cygpath -w "$2")" "$3" ;;
refix) "$G" "$P" rz -process libil2cpp.so -noanalysis -scriptPath "$(cygpath -w "$HERE/scripts")" -postScript refix.py ;;
outline) "$G" "$P" rz -process libil2cpp.so -noanalysis -scriptPath "$(cygpath -w "$HERE/scripts")" -postScript outline.py ;;
rebody) "$G" "$P" rz -process libil2cpp.so -noanalysis -scriptPath "$(cygpath -w "$HERE/scripts")" -postScript rebody.py ;;
info) "$G" "$P" rz -process libil2cpp.so -noanalysis -readOnly -scriptPath "$(cygpath -w "$HERE/scripts")" -postScript info.py "$(cygpath -w "$2")" "$3" ;;
trace) "$G" "$P" rz -process libil2cpp.so -noanalysis -readOnly -scriptPath "$(cygpath -w "$HERE/scripts")" -postScript trace.py "$(cygpath -w "$2")" "$3" ;;
dis) "$G" "$P" rz -process libil2cpp.so -noanalysis -readOnly -scriptPath "$(cygpath -w "$HERE/scripts")" -postScript dis.py "$(cygpath -w "$2")" "$3" "$4" "$5" ;;
fill) "$G" "$P" rz -process libil2cpp.so -noanalysis -scriptPath "$(cygpath -w "$HERE/scripts")" -postScript fill.py ;;
fill2) "$G" "$P" rz -process libil2cpp.so -noanalysis -scriptPath "$(cygpath -w "$HERE/scripts")" -postScript fill2.py "$2" ;;
esac
# xref: tools/ghidra_work/run.sh xref <outfile> <hexRVA[,hexRVA]>   (who calls / references these addresses; use a free project copy via PROJ=projN)
