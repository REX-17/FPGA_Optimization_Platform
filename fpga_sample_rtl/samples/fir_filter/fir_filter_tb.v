`timescale 1ns/1ps
module fir_filter_tb;
reg clk=0,rst=1;reg signed [7:0] x=0;wire signed [17:0] y;integer i;integer p1=0,p2=0,p3=0,expected;always #5 clk=~clk;fir_filter dut(clk,rst,x,y);
integer errors=0;
initial begin
 $dumpfile("waveform.vcd"); $dumpvars(0,fir_filter_tb);
 @(negedge clk);rst=0;
 for(i=0;i<24;i=i+1) begin x=i-12;expected=$signed(x)+2*p1+2*p2+p3;@(negedge clk);if($signed(y)!==expected) errors=errors+1;p3=p2;p2=p1;p1=$signed(x);end
 if(errors==0) $display("VERIFICATION_STATUS: PASS"); else $display("VERIFICATION_STATUS: FAIL");
 $finish;
end
initial begin #100000; $display("VERIFICATION_STATUS: FAIL"); $finish; end
endmodule
