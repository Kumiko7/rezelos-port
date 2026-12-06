#!/bin/bash
# tr.sh <class> <rva-hex-or-name-substring> : print trace of one function, noise removed, string slots decoded
cd "$(dirname "$0")/../../tools/ghidra_work/traces"
awk -v pat="$2" '/^=== /{p=($0 ~ pat)} p' "$1.txt" | grep -v "bl 00d4\|bl 0x00d4\|Object_ctor\|op_Inequality\|op_Equality\|IsNullOrEmpty\|META_.*TypeInfo\|mov w[0-9]*,#0x[01]$\|mov w1,#0x1$\|ldr MM_.*get_Instance\|get_AdvPlayer\|Singleton_Context" | sed 's/STR_\([0-9a-f]*\)_/STR_\1 /' 
