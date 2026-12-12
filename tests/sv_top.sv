module sv_top (
    input logic clk,
    input logic rst,
    input logic [7:0] a,
    input logic [7:0] b,
    input logic [1:0] op,
    output logic [7:0] y
);

    logic [7:0] alu_result;

    sv_alu alu_inst (
        .a(a),
        .b(b),
        .op(op),
        .result(alu_result)
    );

    always_ff @(posedge clk) begin

        if (rst)
            y <= 8'b0;
        else
            y <= alu_result;

    end

endmodule