module bram_memory (
    input wire clk,
    input wire we,
    input wire [7:0] addr,
    input wire [7:0] data_in,
    output reg [7:0] data_out
);

    reg [7:0] memory [0:255];

    always @(posedge clk) begin

        if (we)
            memory[addr] <= data_in;

        data_out <= memory[addr];

    end

endmodule