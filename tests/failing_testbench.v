`timescale 1ns/1ps

module failing_testbench;

    initial begin
        #10;
        $display("VERIFICATION_STATUS: FAIL");
        $fatal(1, "Intentional verification failure.");
    end

endmodule
