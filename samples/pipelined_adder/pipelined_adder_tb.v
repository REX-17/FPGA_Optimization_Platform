`timescale 1ns/1ps
module pipelined_adder_tb;
reg clk=0,rst=1;reg [7:0] a=0,b=0;wire [8:0] y;integer i;reg [8:0] expected=0;always #5 clk=~clk; pipelined_adder dut(clk,rst,a,b,y);
integer errors=0;
initial begin
 $dumpfile("waveform.vcd"); $dumpvars(0,pipelined_adder_tb);
 @(negedge clk);rst=0;
 for(i=0;i<20;i=i+1) begin a=250-i;b=i+10;@(negedge clk);if(y!==expected) errors=errors+1;expected={1'b0,a}+{1'b0,b};end
 @(negedge clk);if(y!==expected) errors=errors+1;
 if(errors==0) $display("VERIFICATION_STATUS: PASS"); else $display("VERIFICATION_STATUS: FAIL");
 $finish;
end
initial begin #100000; $display("VERIFICATION_STATUS: FAIL"); $finish; end
endmodule
