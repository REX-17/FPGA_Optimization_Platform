module multiplier (
    input clk,
    input [15:0] a,
    input [15:0] b,
    output reg [31:0] y
);

    reg [15:0] a_reg;
    reg [15:0] b_reg;

    always @(posedge clk) begin
        a_reg <= a;
        b_reg <= b;
        y <= a_reg * b_reg;
    end

endmodule