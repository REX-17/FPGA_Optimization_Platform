module datapath(input clk,rst,load,input [7:0] a,b,output reg [8:0] y);
always @(posedge clk) if(rst) y<=0;else if(load) y<={1'b0,a}+{1'b0,b};
endmodule
