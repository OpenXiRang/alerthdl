package Alerthdl;

import ConfigReg::*;
import RegIf::*;
import AlertClass::*;
import AlerthdlRegs::*;

typedef struct {
  Bool pingTimer;
} AlerthdlCfg deriving (Bits, Eq);

interface AlerthdlIfc#(numeric type aw, numeric type dw, numeric type alerts);
  interface RegIf#(aw, dw) regs;
  (* always_ready *) method Bool irq;
endinterface

module mkAlerthdl#(AlerthdlCfg cfg)(AlerthdlIfc#(aw, dw, alerts))
    provisos (Mul#(TDiv#(dw, 8), 8, dw), Add#(_a, 8, aw), Add#(_w0, 32, dw));

  AlerthdlRegsIfc#(aw, dw) r <- mkAlerthdlRegs;
  Integer nAlerts = valueOf(alerts);
  Bit#(16) na16 = fromInteger(nAlerts);

  Reg#(Bool)      regwenR   <- mkConfigReg(True);
  Reg#(Bit#(32))  classCfgR <- mkConfigReg(32'h0000_0003);
  Reg#(Bit#(8))   cntR      <- mkConfigReg(0);
  Reg#(Bool)      escR      <- mkConfigReg(False);

  Reg#(Bool)      cmdP[2]   <- mkCReg(2, False);
  Reg#(Bit#(32))  cmdV[2]   <- mkCReg(2, 0);

  (* no_implicit_conditions, fire_when_enabled *)
  rule drive_regs;
    r.arch_id_in(32'h0600_0084);
    r.cap_in({ 15'b0, pack(cfg.pingTimer), na16 });
    r.version_in(32'h0001_0000);
    r.regwen_in(zeroExtend(pack(regwenR)));
    r.class_cfg_in(classCfgR);
    r.sts_in({ 16'b0, cntR, 6'b0, pack(cfg.pingTimer), pack(escR) });
  endrule

  rule step_alert (cmdP[0]);
    cmdP[0] <= False;
    Bit#(32) v = cmdV[0];
    Bool isFatal = (v[8] == 1'b1);
    Bool isAck   = (v[9] == 1'b1);
    Bit#(8) nextCnt = nextAlertCount(isAck && !isFatal, cntR);
    Bool escNow = shouldEscalate(isFatal, nextCnt, classCfgR[3:0]);
    cntR <= nextCnt;
    // Sticky fatal/escalation latch: once asserted, holds until hardware reset
    if (escNow) escR <= True;
  endrule

  interface RegIf regs;
    method ActionValue#(RegRsp#(dw)) access(RegReq#(aw, dw) req);
      Bit#(8) a = truncate(req.addr);
      if (req.write) begin
        Bit#(32) v = truncate(req.wdata);
        if (a == 8'h00) begin
          if (v[0] == 1'b0) regwenR <= False;
        end else if (a == 8'h08) begin
          if (regwenR) classCfgR <= v;
        end else if (a == 8'h0C && r.ctrl[0] == 1'b1) begin
          cmdP[1] <= True;
          cmdV[1] <= v;
        end
      end
      let rsp <- r.regs.access(req);
      return rsp;
    endmethod
  endinterface

  method Bool irq = escR && (r.ctrl[1] == 1'b1);
endmodule

endpackage
