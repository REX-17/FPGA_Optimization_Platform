`timescale 1ns/1ps
module counter_tb;
reg clk=0,rst=1,en=0; wire [7:0] q; integer i;
always #5 clk=~clk;
counter dut(clk,rst,en,q);
integer errors=0;
initial begin
 $dumpfile("waveform.vcd"); $dumpvars(0,counter_tb);
 @(negedge clk); if(q!==0) errors=errors+1; rst=0; en=1;
 for(i=1;i<=260;i=i+1) begin @(negedge clk); if(q!== (i%256)) errors=errors+1; end
 en=0; @(negedge clk); if(q!==8'd4) errors=errors+1;
 if(errors==0) $display("VERIFICATION_STATUS: PASS"); else $display("VERIFICATION_STATUS: FAIL");
 $finish;
end
initial begin #100000; $display("VERIFICATION_STATUS: FAIL"); $finish; end
endmodule
