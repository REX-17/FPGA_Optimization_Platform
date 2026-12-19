module fifo(input clk,rst,wr_en,rd_en,input [7:0] din,output reg [7:0] dout,output full,empty);
reg [7:0] mem[0:15];reg [3:0] wp,rp;reg [4:0] count;
assign full=(count==16);assign empty=(count==0);
wire push=wr_en&&!full;wire pop=rd_en&&!empty;
always @(posedge clk) if(rst) begin wp<=0;rp<=0;count<=0;dout<=0;end else begin
if(push) begin mem[wp]<=din;wp<=wp+1'b1;end
if(pop) begin dout<=mem[rp];rp<=rp+1'b1;end
case({push,pop}) 2'b10:count<=count+1'b1;2'b01:count<=count-1'b1;default:count<=count;endcase
end
endmodule
