`timescale 1ns/1ps
module fsm_tb;
reg clk=0,rst=1,start=0,done=0; wire [1:0] state; wire busy; always #5 clk=~clk; fsm dut(clk,rst,start,done,state,busy);
integer errors=0;
initial begin
 $dumpfile("waveform.vcd"); $dumpvars(0,fsm_tb);
 @(negedge clk); if(state!==0 || busy!==0) errors=errors+1; rst=0;start=1;
 @(negedge clk); if(state!==1 || busy!==1) errors=errors+1;start=0;
 @(negedge clk); if(state!==1) errors=errors+1;done=1;
 @(negedge clk); if(state!==2 || busy!==0) errors=errors+1;done=0;
 @(negedge clk); if(state!==0) errors=errors+1;
 if(errors==0) $display("VERIFICATION_STATUS: PASS"); else $display("VERIFICATION_STATUS: FAIL");
 $finish;
end
initial begin #100000; $display("VERIFICATION_STATUS: FAIL"); $finish; end
endmodule
