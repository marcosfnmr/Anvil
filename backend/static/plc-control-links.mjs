/** Convert configured PLC logic blocks into diagram edges between components. */
export function plcControlLinks(config = {}) {
  const links = [
    ...(config.control_rules || []).map((rule) => ({
      name: rule.name, inputs: [rule.input_component], outputs: [rule.output_component],
    })),
    ...(config.timers || []).map((rule) => ({
      name: rule.name, inputs: [rule.input_component], outputs: [rule.output_component],
    })),
    ...(config.boolean_rules || []).map((rule) => ({
      name: rule.name,
      inputs: [...new Set([
        rule.input_a_component, rule.input_b_component,
        ...(rule.extra_inputs || []).map((contact) => contact.component),
        ...(rule.parallel_branches || []).flatMap((branch) =>
          (branch.contacts || []).map((contact) => contact.component)),
      ])],
      outputs: [rule.output_component],
    })),
    ...(config.edge_triggers || []).map((rule) => ({
      name: rule.name, inputs: [rule.input_component], outputs: [rule.output_component],
    })),
    ...(config.latches || []).map((rule) => ({
      name: rule.name, inputs: [rule.set_component, rule.reset_component],
      outputs: [rule.output_component],
    })),
    ...(config.counters || []).map((rule) => ({
      name: rule.name, inputs: [rule.count_component, rule.reset_component],
      outputs: [rule.output_component],
    })),
    ...(config.sequences || []).map((rule) => ({
      name: rule.name, inputs: [rule.advance_component, rule.reset_component],
      outputs: rule.steps || [],
    })),
  ];
  return links.filter((link) => link.name && link.outputs.some(Boolean))
    .map((link) => ({
      name: link.name,
      inputs: [...new Set(link.inputs.filter(Boolean))],
      outputs: link.outputs.filter(Boolean),
    }))
    .filter((link) => link.inputs.length > 0);
}
