package warehouse;

@RestController
public class PickController {
    @GetMapping("/picks") public String picks() { return "pending"; }
}
