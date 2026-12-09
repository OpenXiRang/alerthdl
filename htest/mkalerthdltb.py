"""Alerthdl behavioral testbench: regwen lock, threshold escalation, and sticky fatal latch."""
import json
import pathlib
import sys

out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
out.mkdir(parents=True, exist_ok=True)
cfg = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
label = cfg.get("label", "")
k = cfg.get("knobs") or {}
al = int(k.get("alerts", 4))
pt = bool(k.get("pingTimer", True))

(out / f"Alerthdl{label}Tb.bsv").write_text(f'''package Alerthdl{label}Tb;

import ConfigReg::*;
import RegIf::*;
import Alerthdl::*;

(* synthesize *)
module mkAlerthdl{label}Tb(Empty);
  AlerthdlIfc#(8, 32, {al}) dut <- mkAlerthdl(AlerthdlCfg {{ pingTimer: {str(pt).title()} }});
  Reg#(Bit#(8)) step <- mkConfigReg(0);
  Reg#(Bool) bad <- mkConfigReg(False);
  Reg#(Bool) irqObs <- mkConfigReg(False);
  Reg#(Bit#(16)) wdCyc <- mkConfigReg(0);

  rule watchdog;
    wdCyc <= wdCyc + 1;
    if (wdCyc > 500) begin $display("FAIL TIMEOUT AlerthdlTb"); $finish(1); end
  endrule

  rule obs_irq;
    irqObs <= dut.irq;
  endrule

  rule run;
    Bool failNow = False;
    case (step)
      0: noAction;
      1: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h04, write: True, wdata: 32'h3, wstrb: 4'hF }});
      end
      2: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h08, write: True, wdata: 32'h2, wstrb: 4'hF }}); // cfg=2 before lock
      end
      3: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h00, write: True, wdata: 32'h0, wstrb: 4'hF }}); // lock regwen
      end
      4: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h08, write: True, wdata: 32'h9, wstrb: 4'hF }}); // attempt tamper
      end
      5: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h00, write: True, wdata: 32'h1, wstrb: 4'hF }}); // attempt unlock
      end
      6: begin
        let c <- dut.regs.access(RegReq {{ addr: 8'h08, write: False, wdata: 0, wstrb: 4'hF }});
        let w <- dut.regs.access(RegReq {{ addr: 8'h00, write: False, wdata: 0, wstrb: 4'hF }});
        if (c.rdata != 32'h2 || w.rdata != 32'h0) begin $display("FAIL regwen c=%h w=%h", c.rdata, w.rdata); failNow = True; end
      end
      7: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h0C, write: True, wdata: 32'h100, wstrb: 4'hF }}); // fatal alert
      end
      10: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h0C, write: True, wdata: 32'h200, wstrb: 4'hF }}); // ack attempt
      end
      13: begin
        let st <- dut.regs.access(RegReq {{ addr: 8'h10, write: False, wdata: 0, wstrb: 4'hF }});
        if (!irqObs || st.rdata[0] != 1'b1) begin $display("FAIL sticky esc st=%08h irq=%b", st.rdata, irqObs); failNow = True; end
      end
      default: if (step >= 15) begin
        if (bad || failNow) $finish(1);
        else begin $display("PASS AlerthdlTb"); $finish(0); end
      end
    endcase
    if (failNow) bad <= True;
    step <= step + 1;
  endrule
endmodule

endpackage
''', encoding="utf-8", newline="\n")
