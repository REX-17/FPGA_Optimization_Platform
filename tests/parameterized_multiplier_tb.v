`timescale 1ns/1ps

module parameterized_multiplier_tb;

localparam WIDTH = 12;

reg clk;
reg [WIDTH-1:0] a;
reg [WIDTH-1:0] b;

wire [(2*WIDTH)-1:0] y;

integer errors;

parameterized_multiplier #(
    .WIDTH(WIDTH)
) dut (
    .clk(clk),
    .a(a),
    .b(b),
    .y(y)
);

initial clk = 0;
always #5 clk = ~clk;

task check_product;
    input [WIDTH-1:0] x;
    input [WIDTH-1:0] z;

    reg [(2*WIDTH)-1:0] expected;

    begin
        @(negedge clk);

        a = x;
        b = z;
        expected = x * z;

        repeat (2) @(posedge clk);
        #1;

        if (y !== expected) begin
            errors = errors + 1;
            $display("Mismatch: %d * %d = %d, expected %d",
                     x, z, y, expected);
        end
    end
endtask

initial begin
    a = 0;
    b = 0;
    errors = 0;
    
    check_product(0, 0);
    check_product(1, 1);
    check_product(5, 7);
    check_product(12, 15);
    check_product(100, 200);
    check_product(255, 255);
    check_product(1024, 2);
    check_product(2048, 3);
    check_product(4095, 4095);
    check_product(4095, 1);
    $dumpfile("waveform.vcd");
    $dumpvars(0, parameterized_multiplier_tb);

    if (errors == 0)
        $display("VERIFICATION_STATUS: PASS");
    else
        $display("VERIFICATION_STATUS: FAIL");
        $finish;
end

endmodule