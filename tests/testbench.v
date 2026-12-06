`timescale 1ns/1ps

module testbench;

    reg clk;
    reg [7:0] a, b, c, d;
    wire [7:0] y;

    reg [7:0] expected_r1;
    reg [7:0] expected_r2;
    reg [7:0] expected_y;

    reg [7:0] temp1;
    reg [7:0] temp2;
    reg [7:0] temp3;
    reg [7:0] temp4;
    reg [7:0] temp5;

    integer total_checks = 0;
    integer failed_checks = 0;

    timing_stress dut (
        .clk(clk),
        .a(a),
        .b(b),
        .c(c),
        .d(d),
        .y(y)
    );

    initial clk = 0;

    always #5 clk = ~clk;

    // Reference model and verification
    always @(posedge clk) begin

        temp1 = a + b;
        temp2 = temp1 ^ c;
        temp3 = temp2 + d;
        temp4 = temp3 | expected_r1;
        temp5 = temp4 & expected_r2;

        expected_y = expected_r2;
        expected_r2 = expected_r1;
        expected_r1 = temp5;

        #1;

        total_checks = total_checks + 1;

        if (y !== expected_y ||
            dut.r1 !== expected_r1 ||
            dut.r2 !== expected_r2) begin

            failed_checks = failed_checks + 1;

            $display(
                "FAIL: Time=%0t Expected y=%d Actual y=%d",
                $time, expected_y, y
            );

        end else begin

            $display(
                "PASS: Time=%0t Expected y=%d Actual y=%d",
                $time, expected_y, y
            );

        end

    end

    initial begin

        $dumpfile("waveform.vcd");
        $dumpvars(0, testbench);

        // Initialise DUT registers
        dut.r1 = 8'hA5;
        dut.r2 = 8'hFF;
        dut.y = 8'h00;

        // Initialise reference model
        expected_r1 = 8'hA5;
        expected_r2 = 8'hFF;
        expected_y = 8'h00;

        // Test case 1
        a = 10;
        b = 20;
        c = 5;
        d = 3;

        #40;

        // Test case 2
        a = 15;
        b = 25;
        c = 8;
        d = 4;

        #40;

        // Test case 3
        a = 50;
        b = 30;
        c = 12;
        d = 6;

        #40;

        // Test case 4
        a = 0;
        b = 0;
        c = 0;
        d = 0;

        #40;

        // Test case 5
        a = 255;
        b = 255;
        c = 128;
        d = 255;

        #40;

        $display("----------------------------");
        $display("Total Checks: %0d", total_checks);
        $display("Failed Checks: %0d", failed_checks);

        if (failed_checks == 0 && total_checks > 0) begin

            $display("VERIFICATION_STATUS: PASS");

        end else begin

            $display("VERIFICATION_STATUS: FAIL");
            $fatal(1, "Functional verification failed.");

        end

        $finish;

    end

endmodule