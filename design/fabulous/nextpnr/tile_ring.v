// Issue #477: a four-stage registered ring, one flip-flop in each LOGIC4 tile
// of the 2x2 fabric. The BEL attributes fix the placement so that the four
// cell-to-cell nets go east, south, west and north:
//
//   u0 X1Y1 --E--> u1 X2Y1
//   ^                  |
//   N                  S
//   |                  v
//   u3 X1Y2 <--W-- u2 X2Y2
//
// u0 XORs the ring with I1, which is left unconnected: the bench uses it to
// load values into the ring. u1..u3 pass I0 through. EN, SR and the other LUT
// inputs are also unconnected and supplied by the bench (the 2x2 model has no
// pads or constant drivers). The flop clock is the BEL's implicit UserCLK.
module top;
    (* keep *) wire q0;
    (* keep *) wire q1;
    (* keep *) wire q2;
    (* keep *) wire q3;
    (* keep, BEL="X1Y1/A" *) lut4_ff_bel #(.INIT(16'h6666), .FF(1'b1)) u0 (.I0(q3), .O(q0));
    (* keep, BEL="X2Y1/A" *) lut4_ff_bel #(.INIT(16'hAAAA), .FF(1'b1)) u1 (.I0(q0), .O(q1));
    (* keep, BEL="X2Y2/A" *) lut4_ff_bel #(.INIT(16'hAAAA), .FF(1'b1)) u2 (.I0(q1), .O(q2));
    (* keep, BEL="X1Y2/A" *) lut4_ff_bel #(.INIT(16'hAAAA), .FF(1'b1)) u3 (.I0(q2), .O(q3));
endmodule
