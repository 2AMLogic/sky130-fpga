// Issue #477 (EXPERIMENTAL, stand-in switch matrix): replay the four-stage
// registered ring of design/fabulous/nextpnr/tile_ring.v on the generated 2x2
// eFPGA, one flip-flop per LOGIC4 tile, clocked through the fabric's own
// UserCLK.
//
// Flop state before the reset below is NOT specified. lut4_ff_bel has no
// initial value, and eFPGA_top drives UserCLK from the configuration CLK, so
// the flops see edges while the stream loads, with EN/SR coming from a partly
// configured fabric. The bench prints what it reads there and checks nothing.
// The known state comes from one clock with SR=1 (EN=0): every output reads 0.
//
// The 2x2 model has no pads or constant drivers, so the bench forces SR, EN,
// the unconnected LUT inputs, and u0's I1 (`inj` below, XORed into the ring).
//
// Checks, per clock cycle and per output: unchanged after the inputs change
// with CLK low, the expected value after the rising edge, and the same value
// after the falling edge. Separately, any output change that is not at a rising
// edge is counted. Unknown (X) values are mismatches.
`timescale 1ns/1ps
module tb_fabric_ring;
    localparam CFG_N = 158;
    reg clk = 0, reset_n = 0, write_strobe = 0;
    reg [31:0] word = 0;
    eFPGA_top dut (.CLK(clk), .resetn(reset_n), .SelfWriteData(word),
                   .SelfWriteStrobe(write_strobe), .Rx(1'b1), .s_clk(1'b0), .s_data(1'b0));

    // Placement fixed by the BEL attributes in tile_ring.v.
`define U0 dut.eFPGA_inst.Tile_X1Y1_LOGIC4.Inst_LA_lut4_ff_bel
`define U1 dut.eFPGA_inst.Tile_X2Y1_LOGIC4.Inst_LA_lut4_ff_bel
`define U2 dut.eFPGA_inst.Tile_X2Y2_LOGIC4.Inst_LA_lut4_ff_bel
`define U3 dut.eFPGA_inst.Tile_X1Y2_LOGIC4.Inst_LA_lut4_ff_bel
    wire [3:0] ring = {`U3.O, `U2.O, `U1.O, `U0.O};
    wire [4*CFG_N-1:0] latched = {dut.eFPGA_inst.Tile_X2Y2_LOGIC4.ConfigBits,
                                   dut.eFPGA_inst.Tile_X1Y2_LOGIC4.ConfigBits,
                                   dut.eFPGA_inst.Tile_X2Y1_LOGIC4.ConfigBits,
                                   dut.eFPGA_inst.Tile_X1Y1_LOGIC4.ConfigBits};
    reg [4*CFG_N-1:0] expected_cfg;
    reg sr = 0, en = 0, armed = 0;
    reg [3:0] expected;
    real last_rise = -1;
    integer fd, bytes_read, i, checks = 0, failures = 0, off_edge = 0;
    string bin_path, cfg_path;

    task tick;
        begin
            #5; last_rise = $realtime; clk = 1;
            #5; clk = 0;
        end
    endtask

    task check;
        integer b;
        begin
            for (b = 0; b < 4; b = b + 1) begin
                checks = checks + 1;
                if (ring[b] !== expected[b]) failures = failures + 1;
            end
        end
    endtask

    // Icarus cannot force a bit select to a variable, so force a constant.
    task set_inj(input value);
        begin
            if (value) force `U0.I[1] = 1'b1;
            else force `U0.I[1] = 1'b0;
        end
    endtask

    // One cycle: change the inputs with CLK low, then clock once.
    task cycle(input next_sr, input next_en, input next_inj);
        begin
            sr = next_sr; en = next_en;
            set_inj(next_inj);
            #4; check;  // held: inputs alone change no output
            last_rise = $realtime + 1; #1; clk = 1;
            if (sr) expected = 4'b0000;
            else if (en) expected = {expected[2:0], expected[3] ^ next_inj};
            #4; check;  // registered value after the rising edge
            #1; clk = 0;
            #4; check;  // held across the falling edge
            #1;
        end
    endtask

    always @(ring) if (armed && $realtime != last_rise) off_edge = off_edge + 1;

    initial begin
        if (!$value$plusargs("bin=%s", bin_path) || !$value$plusargs("cfg=%s", cfg_path))
            $fatal(1, "missing +bin or +cfg");
        fd = $fopen(bin_path, "rb");
        if (!fd) $fatal(1, "cannot open bitstream");
        repeat (3) tick;
        reset_n = 1;
        bytes_read = $fread(word, fd);
        while (bytes_read == 4) begin
            write_strobe = 1;
            tick;
            write_strobe = 0;
            repeat (3) tick;
            bytes_read = $fread(word, fd);
        end
        if (bytes_read != 0) $fatal(1, "partial bitstream word");
        $fclose(fd);
        fd = $fopen(cfg_path, "r");
        if (!fd || $fscanf(fd, "%h", expected_cfg) != 1) $fatal(1, "cannot read cfg");
        $fclose(fd);
        if ($isunknown(latched) || latched !== expected_cfg)
            $fatal(1, "generated ConfigMem readback differs from decoded stream");

        force `U0.SR = sr;
        force `U1.SR = sr;
        force `U2.SR = sr;
        force `U3.SR = sr;
        force `U0.EN = en;
        force `U1.EN = en;
        force `U2.EN = en;
        force `U3.EN = en;
        force `U0.I[3:2] = 0;
        set_inj(0);
        force `U1.I[3:1] = 0;
        force `U2.I[3:1] = 0;
        force `U3.I[3:1] = 0;
        #20;
        $display("INFO: before reset (unspecified, not checked) ring=%b", ring);

        // Reset. No check before this edge: there is no defined value yet.
        sr = 1;
        #5; tick;
        expected = 4'b0000;
        #5; check;
        armed = 1;
        // Load 1,0,1,1 through u0 (the ring output is still 0 for four cycles).
        cycle(0, 1, 1);
        cycle(0, 1, 0);
        cycle(0, 1, 1);
        cycle(0, 1, 1);
        // Two laps with the pattern circulating.
        for (i = 0; i < 8; i = i + 1) cycle(0, 1, 0);
        // Enable low: every flop holds, whatever inj does.
        cycle(0, 0, 1);
        cycle(0, 0, 0);
        cycle(0, 0, 1);
        // Invert what enters u0 for one lap, then circulate the result.
        for (i = 0; i < 4; i = i + 1) cycle(0, 1, 1);
        for (i = 0; i < 4; i = i + 1) cycle(0, 1, 0);
        // Reset has priority over enable.
        cycle(0, 1, 1);
        cycle(1, 1, 1);
        cycle(0, 1, 0);

        if (failures == 0 && off_edge == 0)
            $display("PASS: tb_fabric_ring (%0d checks, 0 failures, 0 off-edge changes)", checks);
        else
            $display("FAIL: tb_fabric_ring (%0d checks, %0d failures, %0d off-edge changes)",
                     checks, failures, off_edge);
        $finish;
    end
`undef U0
`undef U1
`undef U2
`undef U3
endmodule
