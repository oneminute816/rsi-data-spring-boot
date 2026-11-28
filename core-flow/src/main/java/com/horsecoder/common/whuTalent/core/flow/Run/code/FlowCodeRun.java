package com.horsecoder.common.whuTalent.core.flow.Run.code;

import cc.eamon.open.flow.core.FlowEngine;
import cc.eamon.open.flow.core.stereotype.Flow;
import cc.eamon.open.flow.spring.FlowComponent;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.horsecoder.common.whuTalent.core.flow.bench.SpreadsheetBenchRunner;
import org.springframework.beans.factory.annotation.Autowired;

import java.lang.String;


/**
 * 运行
 * @com.horsecoder.common.whuTalent.skillTesting.core/FLOW_RUN
 * <p>
 * Author: horsecoder
 * Email: eamon@horsecoder.com
 */
@FlowComponent
public class FlowCodeRun {

    @Autowired
    private SpreadsheetBenchRunner spreadsheetBenchRunner;

    @Autowired
    private ObjectMapper objectMapper;

    /**
     * 运行
     * FLOW_CODE_RUN
     *
     * @param structure 结构
     * @result result 结果
     */
    @Flow("FLOW_CODE_RUN")
    public void flowCodeRun(
            String structure
    ) throws Exception {
        String result = null;
        if (structure != null) {
            JsonNode view = objectMapper.readTree(structure);
            if (view != null && view.path("id").asText("").startsWith("spreadsheetbench-")) {
                result = objectMapper.writeValueAsString(spreadsheetBenchRunner.runStructure(structure));
            }
        }
        FlowEngine.instance().register("result", result);
    }


}
