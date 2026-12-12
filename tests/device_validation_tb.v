
`timescale 1ns/1ps

module device_validation_tb;

    reg clk;
    reg rst;
    reg en;

    wire [3:0] count;

    integer i;
    integer errors;

    device_validation dut (
        .clk(clk),
        .rst(rst),
        .en(en),
        .count(count)
    );

    initial clk = 0;

    always #5 clk = ~clk;

    initial begin

        $dumpfile("outputs/device_validation.vcd");
        $dumpvars(0, device_validation_tb);

        errors = 0;
        rst = 1;
        en = 0;

        @(posedge clk);
        #1;

        if (count !== 4'd0)
            errors = errors + 1;

        @(negedge clk);
        rst = 0;
        en = 1;

        // Check counting and overflow

        for (i = 1; i <= 20; i = i + 1) begin

            @(posedge clk);
            #1;

            if (count !== (i % 16)) begin

                errors = errors + 1;

                $display(
                    "Count mismatch: expected %0d, got %0d",
                    i % 16, count
                );

            end

        end

        // Check enable functionality

        @(negedge clk);
        en = 0;

        repeat (3) begin

            @(posedge clk);
            #1;

            if (count !== 4'd4)
                errors = errors + 1;

        end

        // Check reset functionality

        @(negedge clk);
        rst = 1;

        @(posedge clk);
        #1;

        if (count !== 4'd0)
            errors = errors + 1;

        if (errors == 0)
            $display("VERIFICATION_STATUS: PASS");
        else
            $display("VERIFICATION_STATUS: FAIL");

        $finish;

    end

endmodule
