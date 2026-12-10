`timescale 1ns/1ps

module parameterized_tb;

    parameter WIDTH = 32;

    reg clk;
    reg [WIDTH-1:0] a;
    reg [WIDTH-1:0] b;

    wire [WIDTH-1:0] y;

    reg [WIDTH-1:0] expected;

    integer errors;

    parameterized #(
        .WIDTH(WIDTH)
    ) dut (
        .clk(clk),
        .a(a),
        .b(b),
        .y(y)
    );

    initial clk = 0;

    always #5 clk = ~clk;

    task check_sum;

        input [WIDTH-1:0] input_a;
        input [WIDTH-1:0] input_b;

        begin

            @(negedge clk);

            a = input_a;
            b = input_b;

            expected = input_a + input_b;

            @(posedge clk);

            #1;

            if (y !== expected) begin

                errors = errors + 1;

                $display(
                    "FAIL: %d + %d = %d, expected %d",
                    a, b, y, expected
                );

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
        $dumpvars(0, parameterized_tb);

        a = 0;
        b = 0;
        errors = 0;

        check_sum(0, 0);
        check_sum(10, 20);
        check_sum(100, 200);
        check_sum(255, 255);
        check_sum(65535, 1);
        check_sum(100000, 200000);
        check_sum(1000000, 2000000);
        check_sum({WIDTH{1'b1}}, 1);

        if (errors == 0) begin

            $display("VERIFICATION_STATUS: PASS");

        end

        else begin

            $display("VERIFICATION_STATUS: FAIL");

            $fatal(1, "Adder verification failed");

        end

        $finish;

    end

endmodule