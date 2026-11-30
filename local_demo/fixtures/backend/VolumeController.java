
package example;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
@RestController
@RequestMapping("/volumes")
public class VolumeController {
    @GetMapping
    public String list() { return ""; }
    @GetMapping("/{unit-id}")
    public String getVolume(@PathVariable("unit-id") String value) { return value; }
}
