module fsm(input clk,rst,start,done,output reg [1:0] state,output busy);
assign busy=(state==1);
always @(posedge clk) if(rst) state<=0; else case(state)
0: if(start) state<=1; 1: if(done) state<=2; 2: state<=0; default: state<=0;
endcase
endmodule
