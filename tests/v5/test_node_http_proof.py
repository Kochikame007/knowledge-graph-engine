import unittest

from kge_v5.proof.node_http_proof import DefaultAuthority, PostOptions, default_authority, post_options


POST = """
function (product, complete) {
  var settings = {
    uri: addresses.inventory + "/" + account + "/records",
    method: "POST",
    json: true,
    body: {itemId: product.id, unitPrice: product.price}
  };
  console.log("Sending " + settings.uri + " body " + JSON.stringify(settings.body));
  submit(settings, function (error, reply, body) {
    complete(error, reply.statusCode);
  });
}
"""

ENDPOINTS = """
(function () {
  'use strict';
  var util = require('util');
  var domain = "";
  process.argv.forEach(function (val, index, array) {
    var arg = val.split("=");
    if (arg.length > 1) {
      if (arg[0] == "--domain") {
        domain = "." + arg[1];
        console.log("Setting domain to:", domain);
      }
    }
  });
  module.exports = {
    inventory: util.format("http://ware%s/accounts", domain),
    catalog: util.format("http://product%s", domain),
  };
}());
"""


class CommonJsHttpProofTests(unittest.TestCase):
    def test_explicit_post_options_preserve_dynamic_slot_and_binding_names(self):
        expected = PostOptions("submit", "addresses", "inventory", "account", "records")
        self.assertEqual(post_options(POST), expected)
        self.assertEqual(post_options(POST.replace('  console.log("Sending " + settings.uri + " body "'
                                                   " + JSON.stringify(settings.body));\n", "")), expected)

    def test_post_options_reject_unproved_call_shapes(self):
        for before, after in (
                ('"POST"', '"GET"'),
                ('"POST"', '"POST", method: "GET"'),
                ('"/records"', '"/records/extra"'),
                ("account +", "account.toString() +"),
                ("submit(settings", "submit(other"),
                ("submit(settings", "return (settings"),
                ("submit(settings", "other.submit(settings"),
                ("  submit(settings", "  return;\n  submit(settings"),
                ("  submit(settings", "  settings.method = 'GET';\n  submit(settings"),
                ("  submit(settings", "  let submit = fake;\n  submit(settings"),
                ("console.log", "other.log"),
                ("product.price", "foreign.price"),
                ("body) {", "reply) {"),
                ("submit(settings", "\\u0073ubmit(settings")):
            with self.subTest(before=before, after=after):
                self.assertIn(before, POST)
                self.assertIsNone(post_options(POST.replace(before, after, 1)))

    def test_default_authority_is_derived_from_the_selected_export(self):
        self.assertEqual(default_authority(ENDPOINTS, "inventory"), DefaultAuthority("ware", "/accounts"))
        self.assertEqual(default_authority(ENDPOINTS, "catalog"), DefaultAuthority("product", ""))
        self.assertIsNone(default_authority(ENDPOINTS, "other"))

    def test_default_authority_rejects_alternative_binding_or_override(self):
        for before, after in (
                ('var domain = ""', 'var domain = getDefault()'),
                ("require('util')", "require('./substitute')"),
                ("arg[0] ==", "arg[0] = ="),
                ("arg[0] ==", "arg[0] !="),
                ('domain = "." + arg[1]', 'domain = "." + (arg[1] || "fallback")'),
                ("  module.exports", '  domain = ".new";\n  module.exports'),
                ("http://ware%s/accounts", "http://ware%s:8080/accounts"),
                ("http://ware%s/accounts", "http://ware%s/accounts?other=yes"),
                ("inventory: util.format", "__proto__: util.format"),
                ('catalog: util.format("http://product%s"', 'inventory: util.format("http://product%s"'),
                ("}());", "module.exports = replacement;\n}());")):
            with self.subTest(before=before, after=after):
                self.assertIn(before, ENDPOINTS)
                self.assertIsNone(default_authority(ENDPOINTS.replace(before, after, 1), "inventory"))
