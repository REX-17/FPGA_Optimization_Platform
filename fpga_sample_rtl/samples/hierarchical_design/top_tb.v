`timescale 1ns/1ps
module top_tb;
reg clk=0,rst=1,en=0;reg [7:0] a=0,b=0;wire [8:0] y;wire valid;always #5 clk=~clk;top dut(clk,rst,en,a,b,y,valid);
integer errors=0;
initial begin
 $dumpfile("waveform.vcd"); $dumpvars(0,top_tb);
 @(negedge clk);rst=0;en=1;a=200;b=100;@(negedge clk);if(y!==300 || valid!==1) errors=errors+1;
 en=0;a=1;b=2;@(negedge clk);if(y!==300 || valid!==0) errors=errors+1;
 en=1;@(negedge clk);if(y!==3 || valid!==1) errors=errors+1;
 if(errors==0) $display("VERIFICATION_STATUS: PASS"); else $display("VERIFICATION_STATUS: FAIL");
 $finish;
end
initial begin #100000; $display("VERIFICATION_STATUS: FAIL"); $finish; end
endmodule
