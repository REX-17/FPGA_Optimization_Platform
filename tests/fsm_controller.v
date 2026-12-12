module fsm_controller (
    input wire clk,
    input wire rst,
    input wire start,
    input wire done,
    output reg busy,
    output reg complete
);

    localparam IDLE    = 2'b00;
    localparam PROCESS = 2'b01;
    localparam FINISH  = 2'b10;

    reg [1:0] state;
    reg [1:0] next_state;

    always @(posedge clk) begin

        if (rst)
            state <= IDLE;
        else
            state <= next_state;

    end

    always @(*) begin

        next_state = state;
        busy = 0;
        complete = 0;

        case (state)

            IDLE: begin
                if (start)
                    next_state = PROCESS;
            end

            PROCESS: begin
                busy = 1;

                if (done)
                    next_state = FINISH;
            end

            FINISH: begin
                complete = 1;
                next_state = IDLE;
            end

            default: begin
                next_state = IDLE;
            end

        endcase

    end

endmodule