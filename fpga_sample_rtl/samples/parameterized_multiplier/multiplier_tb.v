`timescale 1ns/1ps
module multiplier_tb;
parameter WIDTH=8;reg clk=0,rst=1;reg [WIDTH-1:0] a=0,b=0;wire [2*WIDTH-1:0] y;reg [2*WIDTH-1:0] expected;integer i;always #5 clk=~clk;multiplier #(.WIDTH(WIDTH)) dut(clk,rst,a,b,y);
integer errors=0;
initial begin
 $dumpfile("waveform.vcd"); $dumpvars(0,multiplier_tb);
 @(negedge clk);rst=0;
 for(i=0;i<32;i=i+1) begin a=i;b=31-i;expected=a*b;@(negedge clk);if(y!==expected) errors=errors+1;end
 a={WIDTH{1'b1}};b=a;expected=a*b;@(negedge clk);if(y!==expected) errors=errors+1;
 if(errors==0) $display("VERIFICATION_STATUS: PASS"); else $display("VERIFICATION_STATUS: FAIL");
 $finish;
end
initial begin #100000; $display("VERIFICATION_STATUS: FAIL"); $finish; end
endmodule
