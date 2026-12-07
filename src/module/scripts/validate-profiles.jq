# One generic fallback, unique identities/projects, bounded data and known actions.
def exact($keys): type == "object" and (keys | sort) == ($keys | sort);
def text: type == "string" and length > 0 and length <= 128 and (test("[\\x00-\\x1f\\x7f]") | not);
def identifier: text and test("^[a-zA-Z_][a-zA-Z0-9_,.-]*$");
def project: type == "string" and test("^[1-9][0-9]{0,9}$") and (tonumber <= 4294967295);
def observation: type == "string" and test("^([1-9][0-9]{0,9}|0x[0-9a-f]{1,8})$");
def uint: type == "number" and . >= 0 and . <= 4294967295 and floor == .;
def names: type == "array" and length > 0 and length <= 64 and all(.[]; identifier) and length == (unique | length);
def groups($fields; $list): type == "array" and length <= 32 and all(.[];
  exact($fields) and (.symbol | identifier) and (.[$list] | names))
  and (map(.symbol) | length == (unique | length));
def dtbo:
  exact(["projects","project_property","protocol","set_properties","copy_properties","strategies"])
  and (.projects | type == "array" and length > 0 and length <= 16
    and all(.[]; exact(["id","aliases","reference"]) and (.id | project) and (.reference | project)
      and (.aliases | type == "array" and length <= 16 and all(.[]; observation)))
    and ([.[] | .id, .aliases[]] | length == (unique | length)))
  and (.project_property | identifier)
  and (.protocol | exact(["symbol","property","id","power_w","values"])
    and (.symbol | identifier) and (.property | identifier) and (.id | uint) and (.power_w | uint and . > 0)
    and (.values | type == "array" and length > 0 and length <= 128 and length % 2 == 0 and all(.[]; uint))
    and (. as $p | any(range(0; $p.values|length; 2); $p.values[.] == $p.id and $p.values[.+1] == $p.power_w)))
  and (.set_properties | type == "array" and length <= 32 and all(.[];
    exact(["symbol","property","type","values"]) and (.symbol | identifier) and (.property | identifier)
    and (.type == "i" or .type == "x") and (.values | type == "array" and length <= 128 and all(.[]; uint))))
  and (.copy_properties | groups(["symbol","properties"]; "properties"))
  and (.strategies | groups(["symbol","subtrees","property_prefix"]; "subtrees") and all(.[]; .property_prefix | identifier));
def profile:
  exact(["schema","id","name","match_projects","partitions","actions","dtbo"])
  and .schema == 1 and (.id | type == "string" and test("^[a-z][a-z0-9-]{0,47}$")) and (.name | text)
  and (.match_projects | type == "array" and length <= 32 and all(.[]; observation) and length == (unique|length))
  and ((.id == "generic") == (.match_projects | length == 0))
  and (.partitions | exact(["abl","recovery","dtbo","vbmeta","xbl_config"])
    and all(.[]; type == "string" and test("^[a-z][a-z0-9_]{0,47}$") and (test("_[ab]$") | not))
    and ([.[]] | length == (unique | length)))
  and (.actions | exact(["dtbo_pps55","abl","recovery"]) and all(.[]; type == "boolean"))
  and (if .dtbo == null then .actions.dtbo_pps55 == false else
    (.dtbo | dtbo) and (. as $p | all(.dtbo.projects[] | .id, .aliases[]; . as $id | $p.match_projects | index($id) != null)) end);
if length > 0 and length <= 32 and all(.[]; profile)
  and (map(.id) | length == (unique | length))
  and (map(select(.id == "generic")) | length == 1)
  and ([.[].match_projects[]] | length == (unique | length))
then . else error("Invalid or ambiguous device profiles") end
