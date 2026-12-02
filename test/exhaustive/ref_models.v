// Reference models written from the published definitions, independent of src/project.v.
`default_nettype none

// RV32I base ISA (RISC-V Unprivileged Spec, ch. 2.4): ADD SUB XOR OR AND SLL SRL SRA SLT SLTU.
// op encoding is the chip's ctrl[3:0]; any other op behaves as ADD.
module ref_rv32i_alu (input wire [3:0] op, input wire [31:0] a, input wire [31:0] b, output reg [31:0] y);
  wire [32:0] diff = {1'b0, a} + {1'b0, ~b} + 33'd1;      // a - b with carry-out = no borrow
  wire [63:0] sext = {{32{a[31]}}, a};
  wire [63:0] sra  = sext >> b[4:0];
  wire lt_signed = (a[31] != b[31]) ? a[31] : diff[31];
  always @(*) begin
    case (op)
      4'd1: y = diff[31:0];
      4'd2: y = a ^ b;
      4'd3: y = a | b;
      4'd4: y = a & b;
      4'd5: y = a << b[4:0];
      4'd6: y = a >> b[4:0];
      4'd7: y = sra[31:0];
      4'd8: y = {31'd0, lt_signed};
      4'd9: y = {31'd0, ~diff[32]};
      default: y = a + b;
    endcase
  end
endmodule

// IEEE-754 binary32 product of two bfloat16 values. Exact: the 8-bit x 8-bit significand product has at
// most 16 bits and fits the 24-bit binary32 significand, so no rounding occurs. Subnormal inputs are read
// as zero and products below the binary32 normal range return signed zero (flush-to-zero).
module ref_bf16_mul_fp32 (input wire [15:0] a, input wire [15:0] b, output reg [31:0] fp32_out);
  wire s = a[15] ^ b[15];
  wire a_inf = &a[14:7] && a[6:0] == 0, b_inf = &b[14:7] && b[6:0] == 0;
  wire a_nan = &a[14:7] && a[6:0] != 0, b_nan = &b[14:7] && b[6:0] != 0;
  wire a_zero = a[14:7] == 0, b_zero = b[14:7] == 0;            // zero or subnormal (read as zero)
  wire [15:0] p = {1'b1, a[6:0]} * {1'b1, b[6:0]};             // exact significand product
  wire signed [11:0] e_unb = $signed({4'd0, a[14:7]}) + $signed({4'd0, b[14:7]}) - 12'sd127 + (p[15] ? 12'sd1 : 12'sd0);
  wire [22:0] frac = p[15] ? {p[14:0], 8'd0} : {p[13:0], 9'd0};
  always @(*) begin
    if (a_nan || b_nan || (a_inf && b_zero) || (b_inf && a_zero)) fp32_out = 32'h7FC00000;
    else if (a_inf || b_inf)  fp32_out = {s, 8'hFF, 23'd0};
    else if (a_zero || b_zero) fp32_out = {s, 31'd0};
    else if (e_unb <= 0)      fp32_out = {s, 31'd0};                   // below the normal range: flush to zero
    else if (e_unb >= 255)    fp32_out = {s, 8'hFF, 23'd0};            // overflow: infinity
    else                      fp32_out = {s, e_unb[7:0], frac};
  end
endmodule
