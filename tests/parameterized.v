module parameterized #(
    parameter WIDTH = 16
)(
    input clk,
    input [WIDTH-1:0] a,
    input [WIDTH-1:0] b,
    output reg [WIDTH-1:0] y
);

always @(posedge clk) begin
    y <= a + b;
end

endmodule
