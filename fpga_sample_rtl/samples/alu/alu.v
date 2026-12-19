module alu(input [7:0] a,b,input [2:0] op,output reg [7:0] y);
always @* case(op)
0:y=a+b; 1:y=a-b; 2:y=a&b; 3:y=a|b; 4:y=a^b; 5:y=a<<1; 6:y=a>>1; 7:y=(a<b)?8'd1:8'd0;
endcase
endmodule
