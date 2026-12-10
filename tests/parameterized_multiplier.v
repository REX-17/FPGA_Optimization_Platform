module parameterized_multiplier #(
    parameter WIDTH = 16
)(
    input wire clk,
    input wire [WIDTH-1:0] a,
    input wire [WIDTH-1:0] b,
    output reg [(2*WIDTH)-1:0] y
);

reg [WIDTH-1:0] a_reg;
reg [WIDTH-1:0] b_reg;

always @(posedge clk) begin
    a_reg <= a;
    b_reg <= b;
    y <= a_reg * b_reg;
end

endmodule