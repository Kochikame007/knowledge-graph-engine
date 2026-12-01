
package example;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
// The volume handler is unchanged at the newer pin.
@RestController
@RequestMapping("/volumes")
public class VolumeController {
    @GetMapping
    public String list() { return ""; }
    @GetMapping("/{unit-id}")
    public String getVolume(@PathVariable("unit-id") String value) { return value; }
}
