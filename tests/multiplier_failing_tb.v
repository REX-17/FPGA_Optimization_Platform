
`timescale 1ns/1ps


module multiplier_tb;

reg clk;
reg [15:0] a;
reg [15:0] b;

wire [31:0] y;

reg [31:0] expected;

integer errors;

multiplier dut (
.clk(clk),
.a(a),
.b(b),
.y(y)
);

initial clk = 0;

always #10 clk = ~clk;

task check_product;

input [15:0] input_a;
input [15:0] input_b;

begin

@(negedge clk);

a = input_a;
b = input_b;

expected = (input_a * input_b) + 1;

repeat (2) @(posedge clk);

#1;

if (y !== expected) begin

errors = errors + 1;

$display(
"FAIL: %d * %d = %d, expected %d",
a, b, y, expected
);

end

else begin

$display(
"PASS: %d * %d = %d",
a, b, y
);

end

end

endtask

initial begin

$dumpfile("waveform.vcd");
$dumpvars(0, multiplier_tb);

a = 0;
b = 0;
errors = 0;

check_product(0, 0);
check_product(2, 3);
check_product(10, 20);
check_product(100, 200);
check_product(255, 255);
check_product(1024, 512);
check_product(65535, 65535);
check_product(65535, 0);
check_product(1, 65535);
check_product(32768, 2);

if (errors == 0) begin

$display("VERIFICATION_STATUS: PASS");

end

else begin

$display("VERIFICATION_STATUS: FAIL");

$fatal(1, "Multiplier verification failed");

end

$finish;

end

endmodule