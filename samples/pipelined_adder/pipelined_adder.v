module pipelined_adder #(parameter WIDTH=8)(input clk,rst,input [WIDTH-1:0] a,b,output reg [WIDTH:0] y);
reg [WIDTH-1:0] ar,br;
always @(posedge clk) if(rst) begin ar<=0;br<=0;y<=0;end else begin ar<=a;br<=b;y<={1'b0,ar}+{1'b0,br};end
endmodule
