module multiplier #(parameter WIDTH=8)(input clk,rst,input [WIDTH-1:0] a,b,output reg [2*WIDTH-1:0] y);
always @(posedge clk) if(rst) y<=0; else y<=a*b;
endmodule
