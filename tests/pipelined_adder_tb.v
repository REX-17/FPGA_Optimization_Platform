`timescale 1ns/1ps

module pipelined_adder_tb;

    reg clk;
    reg [7:0] a;
    reg [7:0] b;

    wire [8:0] y;

    reg [8:0] expected;
    integer errors;

    pipelined_adder dut (
        .clk(clk),
        .a(a),
        .b(b),
        .y(y)
    );

    initial clk = 0;

    always #10 clk = ~clk;

    task check_sum;
        input [7:0] input_a;
        input [7:0] input_b;

        begin
            @(negedge clk);

            a = input_a;
            b = input_b;

            expected = {1'b0, input_a}
                     + {1'b0, input_b};

            repeat (2) @(posedge clk);

            #1;

            if (y !== expected) begin

                $display(
                    "FAIL: %d + %d = %d, expected %d",
                    a, b, y, expected
                );

                errors = errors + 1;

            end
            else begin

                $display(
                    "PASS: %d + %d = %d",
                    a, b, y
                );

            end
        end
    endtask

    initial begin

        $dumpfile("waveform.vcd");
        $dumpvars(0, pipelined_adder_tb);

        a = 0;
        b = 0;
        errors = 0;

        check_sum(0, 0);
        check_sum(10, 20);
        check_sum(100, 50);
        check_sum(255, 255);
        check_sum(255, 1);
        check_sum(1, 255);
        check_sum(128, 128);
        check_sum(127, 128);
        check_sum(0, 255);
        check_sum(85, 170);

        if (errors == 0) begin

            $display("VERIFICATION_STATUS: PASS");

        end
        else begin

            $display("VERIFICATION_STATUS: FAIL");
            $fatal(1, "Functional verification failed");

        end

        $finish;

    end

endmodule