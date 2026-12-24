// bitstream_load.vh -- shared frame-programming bitstream loader for the four
// generated-tile diagnostic benches (tb_lut_basis, tb_route_diag,
// tb_output_route, tb_ctrl_route). They previously each carried this loader
// inline, byte-identical modulo bench name (issue #268); this include is the
// single copy. The wire-format parser it used to carry is shared further with
// the corpus bench (issue #338) and lives in sim/bitstream_parse.vh, included
// below; what remains here is diagnostic-specific: the wiring-manifest reader,
// the map reader, the frame writer, and the load_bitstream wrapper that
// reconstructs cfg for the repository composition.
//
// The including bench must, before the `include line:
//   `define TB_NAME "<bench name>"   -- verbatim prefix of the FAIL strings
//     (a macro, not %m: inside a task %m expands to the task's scope)
//   `define WIRING_IN                -- iff its suite's manifest carries IN rows
//   `define WIRING_OUT               -- iff its suite's manifest carries OUT rows
// and must already have declared, as its DUT hookup does (sim/tile_dut.vh):
//   reg [157:0] cfg;                               (repository composition)
//   reg [31:0] FrameData; reg [19:0] FrameStrobe;  (under -DGEN_TILE only)
//
// This include declares f_dir, f_list, f_wire, f_map, n_frame_writes,
// in_track and out_track and defines read_diag_plusargs, read_wiring,
// read_map, write_frame, load_bitstream and load_case_and_report_cfg; f_bin,
// the format constants, the parser state and parse_bitstream come from
// bitstream_parse.vh. What genuinely differs per bench stays in the bench:
// the oracles and the case logic. Both sim/run.sh and
// flow/generated_tile_replay.sh already pass -I <sim dir>; no build change.

    reg [8*256-1:0] f_map;
    reg [8*256-1:0] f_dir, f_list, f_wire;
    integer n_frame_writes = 0;

    // the diagnostic benches' common plusarg set and guard
    task read_diag_plusargs;
        begin
            if (!$value$plusargs("dir=%s", f_dir) || !$value$plusargs("list=%s", f_list) ||
                !$value$plusargs("wiring=%s", f_wire) || !$value$plusargs("map=%s", f_map)) begin
                $display("FAIL: %0s: need +dir= +list= +wiring= +map=", `TB_NAME);
                $finish;
            end
        end
    endtask

    // one legal frame write into the generated tile (no-op for the repository composition)
    task write_frame(input integer fr, input [31:0] data);
        begin
`ifdef GEN_TILE
            FrameData = data; #1;
            FrameStrobe = 20'b0; FrameStrobe[fr] = 1'b1; #1;
            FrameStrobe = 20'b0; #1;
            FrameData = ~data ^ 32'h5a5a_a5a5; #1;
            n_frame_writes = n_frame_writes + 1;
`endif
        end
    endtask

`include "bitstream_parse.vh"

    // One wiring-manifest grammar for the four suites: GRID, TILE, optional
    // "IN <lut input> <dir> <idx>" and "OUT <bel> <dir> <idx>" rows, END
    // (written by flow/_stream_gen.py and flow/lut_basis.py). The benches
    // previously each carried a private reader of it (issue #268 kept four);
    // the bench's WIRING_IN / WIRING_OUT defines select the row kinds its own
    // suite's generator emits. A row of a kind left undefined falls through to
    // the rejection branch, as it did in that bench's private reader, and
    // every track of a defined kind must be present (issue #441).
    integer in_track [0:3];    // LUT input i  -> boundary track 4*dir + idx
    integer out_track [0:3];   // BEL output j -> boundary track 4*dir + idx

    task read_wiring;
        reg [8*8-1:0] kw, nm;
        integer a, d, k, r, ok_all, end_seen, i, b;
        begin
            for (i = 0; i < 4; i = i + 1) begin in_track[i] = -1; out_track[i] = -1; end
            ok_all = 1; end_seen = 0; grid_cols = 0; grid_rows = 0; lx = -1; ly = -1;
            fd = $fopen(f_wire, "r");
            if (fd == 0) begin $display("FAIL: %0s: cannot open wiring", `TB_NAME); $finish; end
            r = $fscanf(fd, "%s", kw);
            while (r == 1 && !end_seen) begin
                if (kw == "GRID") r = $fscanf(fd, "%d %d", grid_cols, grid_rows);
                else if (kw == "TILE") r = $fscanf(fd, "%d %d", lx, ly);
`ifdef WIRING_IN
                else if (kw == "IN") begin
                    r = $fscanf(fd, "%d %d %d", a, d, k);
                    if (a < 0 || a > 3 || in_track[a] != -1) ok_all = 0; else in_track[a] = 4*d + k;
                end
`endif
`ifdef WIRING_OUT
                else if (kw == "OUT") begin
                    r = $fscanf(fd, "%s %d %d", nm, d, k);
                    b = (nm == "A") ? 0 : (nm == "B") ? 1 : (nm == "C") ? 2 : (nm == "D") ? 3 : -1;
                    if (b < 0 || out_track[b] != -1) ok_all = 0; else out_track[b] = 4*d + k;
                end
`endif
                else if (kw == "END") end_seen = 1;
                else ok_all = 0;
                if (!end_seen) r = $fscanf(fd, "%s", kw);
            end
            $fclose(fd);
`ifdef WIRING_IN
            for (i = 0; i < 4; i = i + 1) if (in_track[i] < 0) ok_all = 0;
`endif
`ifdef WIRING_OUT
            for (i = 0; i < 4; i = i + 1) if (out_track[i] < 0) ok_all = 0;
`endif
            if (!ok_all || !end_seen || grid_cols < 1 || grid_rows < 3) begin
                $display("FAIL: %0s: bad wiring manifest", `TB_NAME); $finish;
            end
        end
    endtask

    task read_map;
        integer i, cb, pos, r;
        begin
            for (i = 0; i < CFG_N; i = i + 1) cb_pos[i] = -1;
            fd = $fopen(f_map, "r");
            if (fd == 0) begin $display("FAIL: %0s: cannot open map", `TB_NAME); $finish; end
            r = $fscanf(fd, "%d %d", cb, pos);
            while (r == 2) begin
                cb_pos[cb] = pos;
                r = $fscanf(fd, "%d %d", cb, pos);
            end
            $fclose(fd);
            for (i = 0; i < CFG_N; i = i + 1)
                if (cb_pos[i] < 0) begin $display("FAIL: %0s: map misses cfg bit %0d", `TB_NAME, i); $finish; end
        end
    endtask

    // parse_bitstream owns the wire-format checks; on success the repository
    // composition gets cfg from the ConfigMem map (the generated tile is
    // already configured, through write_frame).
    task load_bitstream;
        integer i;
        begin
            parse_bitstream;
`ifndef GEN_TILE
            if (load_ok)
                for (i = 0; i < CFG_N; i = i + 1)
                    cfg[i] = logic_frame[cb_pos[i] / FBITS][cb_pos[i] % FBITS];
`endif
        end
    endtask

    // per-case load shared by the diagnostic benches: build the <dir>/<case>.bin
    // path, load the stream, abort on rejection, and print the storage
    // cross-check CFG line (the generated tile's internal ConfigBits vs the
    // reconstructed cfg).
    task load_case_and_report_cfg(input [8*16-1:0] cid);
        begin
            $sformat(f_bin, "%0s/%0s.bin", f_dir, cid);
            load_bitstream;
            if (!load_ok) begin
                $display("FAIL: %0s: loader rejected case %0s: %0s", `TB_NAME, cid, reject_reason); $finish;
            end
`ifdef GEN_TILE
            $display("CFG %0s %040h", cid, {2'b00, dut.ConfigBits});
`else
            $display("CFG %0s %040h", cid, {2'b00, cfg});
`endif
        end
    endtask
