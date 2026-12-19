module fir_filter(input clk,rst,input signed [7:0] x,output reg signed [17:0] y);
reg signed [7:0] d1,d2,d3;
wire signed [17:0] a=x,b=d1,c=d2,d=d3;
always @(posedge clk) if(rst) begin d1<=0;d2<=0;d3<=0;y<=0;end else begin
y<=a+(b<<<1)+(c<<<1)+d;d3<=d2;d2<=d1;d1<=x;end
endmodule
