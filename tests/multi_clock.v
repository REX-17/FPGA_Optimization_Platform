module multi_clock (
    input clk1,
    input clk2,
    input [7:0] a,
    output reg [7:0] y
);

reg [7:0] r1;

always @(posedge clk1) begin
    r1 <= a;
end

always @(posedge clk2) begin
    y <= r1;
end

endmodule