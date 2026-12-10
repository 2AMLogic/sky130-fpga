# Native OpenSTA query for the extracted experimental composed tile (#117).
read_lef $env(STA_TECH_LEF)
read_lef $env(STA_CELL_LEF)
read_def $env(STA_DEF)
read_liberty $env(STA_LIBERTY)
set_cmd_units -time ns -capacitance pF

proc exactly_one {name objects} {
    if {[llength $objects] != 1 || [get_full_name [lindex $objects 0]] ne $name} {
        error "expected exactly one $name, got $objects"
    }
    return [lindex $objects 0]
}

set clk [exactly_one clk [get_ports clk]]
create_clock -name clk -period 20 $clk
set inputs [lsearch -all -inline -not -exact [all_inputs] $clk]
set_input_delay 0 -clock clk $inputs
set_output_delay 0 -clock clk [all_outputs]
foreach port $inputs {
    dict lappend input_ports [get_full_name $port] $port
}
for {set i 0} {$i < 158} {incr i} {
    set name [format {cfg[%d]} $i]
    set_false_path -from [exactly_one $name [dict get $input_ports $name]]
}

set bel [exactly_one $env(STA_BEL) [get_pins $env(STA_BEL)]]
set matrix [exactly_one $env(STA_MATRIX) [get_pins $env(STA_MATRIX)]]
# Use the bit-level port objects, as in #458, to match the bracketed name literally.
foreach port [all_outputs] {
    dict lappend output_ports [get_full_name $port] $port
}
set track [exactly_one {s_out[3]} [dict get $output_ports {s_out[3]}]]
puts "Selected [get_full_name $bel] -> [get_full_name $matrix] -> [get_full_name $track]; excluded $i cfg inputs"

puts "BEGIN read_spef"
read_spef $env(STA_SPEF)
puts "END read_spef"
report_parasitic_annotation -report_unannotated > $env(STA_OUT)/annotation.txt

# The endpoint control distinguishes an empty route query from a timing setup error.
report_checks -to $track -path_delay max -format json -digits 9 > $env(STA_OUT)/endpoint.json
report_checks -through $bel -through $matrix -to $track \
    -path_delay max -group_path_count 1 -endpoint_path_count 1 \
    -format json -digits 9 > $env(STA_OUT)/bel-to-track.json
