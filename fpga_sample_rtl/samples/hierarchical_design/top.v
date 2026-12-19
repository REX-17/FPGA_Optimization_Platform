module top(input clk,rst,en,input [7:0] a,b,output [8:0] y,output valid);
wire load;controller ctrl(clk,rst,en,load,valid);datapath dp(clk,rst,load,a,b,y);
endmodule
