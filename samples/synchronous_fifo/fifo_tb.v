`timescale 1ns/1ps
module fifo_tb;
reg clk=0,rst=1,wr=0,rd=0;reg [7:0] din=0;wire [7:0] dout;wire full,empty;integer i;always #5 clk=~clk;fifo dut(clk,rst,wr,rd,din,dout,full,empty);
integer errors=0;
initial begin
 $dumpfile("waveform.vcd"); $dumpvars(0,fifo_tb);
 @(negedge clk);if(empty!==1) errors=errors+1;rst=0;wr=1;
 for(i=0;i<16;i=i+1) begin din=i+20;@(negedge clk);end
 if(full!==1) errors=errors+1;din=99;@(negedge clk);wr=0;rd=1;
 for(i=0;i<16;i=i+1) begin @(negedge clk);if(dout!==(i+20)) errors=errors+1;end
 if(empty!==1) errors=errors+1;@(negedge clk);if(dout!==35) errors=errors+1;
 if(errors==0) $display("VERIFICATION_STATUS: PASS"); else $display("VERIFICATION_STATUS: FAIL");
 $finish;
end
initial begin #100000; $display("VERIFICATION_STATUS: FAIL"); $finish; end
endmodule
