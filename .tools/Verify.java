import java.nio.file.*;
import com.intellij.sh.parser.ShParserDefinition;
import com.intellij.lang.impl.PsiBuilderFactoryImpl;
import com.intellij.lang.*;
class Verify {
 public static void main(String[] args)throws Exception{
 com.intellij.mock.MockApplication.setUp(com.intellij.openapi.util.Disposer.newDisposable()); for(String f:args){
 var text=Files.readString(Path.of(f));
 if(f.endsWith(".yaml")) {Object m=new org.yaml.snakeyaml.Yaml().load(text); System.out.println("yaml "+f); continue;}
 var d=new ShParserDefinition();
 var b=new PsiBuilderFactoryImpl().createBuilder(d,d.createLexer(null),text);
 ((LightPsiParser)d.createParser(null)).parseLight(d.getFileNodeType(),b);
 var t=b.getLightTree();
 var nodes=new java.util.ArrayList<LighterASTNode>();nodes.add(t.getRoot());
 for(int i=0;i<nodes.size();i++){var n=nodes.get(i);if(n.getTokenType()==com.intellij.psi.TokenType.ERROR_ELEMENT)throw new Exception(f+" at "+n.getStartOffset());var a=new com.intellij.openapi.util.Ref<LighterASTNode[]>();int count=t.getChildren(n,a);for(int j=0;j<count;j++)nodes.add(a.get()[j]);}
 System.out.println("parsed "+f+" "+nodes.size());
 }
 }
}
