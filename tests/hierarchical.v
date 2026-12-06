module adder (
    input [7:0] a,
    input [7:0] b,
    output [7:0] sum
);

assign sum = a + b;

endmodule


module hierarchical (
    input clk,
    input [7:0] a,
    input [7:0] b,
    output reg [7:0] y
);

wire [7:0] result;

adder u1 (
    .a(a),
    .b(b),
    .sum(result)
);

always @(posedge clk) begin
    y <= result;
end

endmodule