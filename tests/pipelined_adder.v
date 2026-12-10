module pipelined_adder (
    input clk,
    input [7:0] a,
    input [7:0] b,
    output reg [8:0] y
);

    reg [7:0] a_reg;
    reg [7:0] b_reg;

    always @(posedge clk) begin
        a_reg <= a;
        b_reg <= b;
        y <= {1'b0, a_reg} + {1'b0, b_reg};
    end

endmodule