`timescale 1ns/1ps
module alu_tb;
reg [7:0] a=13,b=7; reg [2:0] op; wire [7:0] y; integer i; reg [7:0] expected [0:7];
alu dut(a,b,op,y);
integer errors=0;
initial begin
 $dumpfile("waveform.vcd"); $dumpvars(0,alu_tb);
 expected[0]=20; expected[1]=6; expected[2]=5; expected[3]=15; expected[4]=10; expected[5]=26; expected[6]=6; expected[7]=0;
 for(i=0;i<8;i=i+1) begin op=i; #10; if(y!==expected[i]) errors=errors+1; end
 a=1;b=2;op=7;#10;if(y!==1) errors=errors+1;
 if(errors==0) $display("VERIFICATION_STATUS: PASS"); else $display("VERIFICATION_STATUS: FAIL");
 $finish;
end
initial begin #100000; $display("VERIFICATION_STATUS: FAIL"); $finish; end
endmodule
