module controller(input clk,rst,en,output load,output reg valid);
assign load=en&&!rst;always @(posedge clk) if(rst) valid<=0;else valid<=load;
endmodule
