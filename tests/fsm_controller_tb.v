`timescale 1ns/1ps

module fsm_controller_tb;

    reg clk;
    reg rst;
    reg start;
    reg done;

    wire busy;
    wire complete;

    integer errors;

    fsm_controller dut (
        .clk(clk),
        .rst(rst),
        .start(start),
        .done(done),
        .busy(busy),
        .complete(complete)
    );

    initial clk = 0;

    always #10 clk = ~clk;

    task check_outputs;

        input expected_busy;
        input expected_complete;

        begin

            @(posedge clk);
            #1;

            if (
                busy !== expected_busy ||
                complete !== expected_complete
            ) begin

                $display(
                    "FAIL: busy=%b complete=%b expected=%b,%b",
                    busy,
                    complete,
                    expected_busy,
                    expected_complete
                );

                errors = errors + 1;

            end
            else begin

                $display(
                    "PASS: busy=%b complete=%b",
                    busy,
                    complete
                );

            end

        end

    endtask

    initial begin

        $dumpfile("waveform.vcd");
        $dumpvars(0, fsm_controller_tb);

        errors = 0;
        rst = 1;
        start = 0;
        done = 0;

        check_outputs(0, 0);

        @(negedge clk);
        rst = 0;

        check_outputs(0, 0);

        @(negedge clk);
        start = 1;

        check_outputs(1, 0);

        @(negedge clk);
        start = 0;

        check_outputs(1, 0);

        @(negedge clk);
        done = 1;

        check_outputs(0, 1);

        @(negedge clk);
        done = 0;

        check_outputs(0, 0);

        @(negedge clk);
        start = 1;

        check_outputs(1, 0);

        @(negedge clk);
        rst = 1;
        start = 0;

        check_outputs(0, 0);

        if (errors == 0) begin

            $display("VERIFICATION_STATUS: PASS");

        end
        else begin

            $display("VERIFICATION_STATUS: FAIL");
            $fatal(1, "FSM verification failed");

        end

        $finish;

    end

endmodule
